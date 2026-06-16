"""app.api.main — FastAPI application: routes, dependency injection, Lambda handler.

Merged from:
  - amazon-hackon-mine: context-signal endpoint, catalog_index, session_store,
    _build_template_from_entities, per-entity semantic pooling
  - amazon-hackon-friend: identity/personalization (P1–P5), _resolve_profile,
    /me/profile, /me/orders, profile-aware _run_pipeline

Orchestration for POST /intent (identical for all sources):
    resolve user_id (X-User-Id header, or None for anonymous)
    → fetch order history (empty list for anonymous / unknown user)
    → derive PreferenceProfile (neutral when no history)
    → pick adapter by request.source
    → adapter.to_intent(...)           # raw input → IntentSpec
    → engine.assemble(spec, ..., profile=profile)  # deterministic + personalized
    → explainer.explain(bundle.trace)  # DecisionTrace → explanation string
    → bundle.explanation = explanation
    → return IntentResponse{intent_spec, bundle, catalog_source, catalog_size}
"""

from __future__ import annotations

import os
from contextlib import asynccontextmanager
from typing import Any

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from app.adapters import ambient as ambient_adapter
from app.adapters import page as page_adapter
from app.adapters import typed as typed_adapter
from app.adapters import context_signal as context_signal_adapter
from app.adapters.ambient import UnknownEventTypeError
from app.ai.decomposer import DecompositionError, decompose as _decompose
from app.ai.explainer import explain
from app.ai.gateway import LLMGateway, build_gateway
from app.catalog.loader import load_catalog, load_templates
from app.catalog.embeddings_loader import load_embeddings
from app.catalog.session_store import get_session, save_session
from app.contracts import (
    Bundle,
    BundleTotals,
    ConfirmResponse,
    ContextSignalRequest,
    DecisionTrace,
    IntentRequest,
    IntentResponse,
    OrdersResponse,
    Product,
    ProfileResponse,
    SelectedItem,
)
from app.contracts.models import BundleTemplate, PreferenceProfile, Slot, User
from app.engine.assembler import assemble
from app.engine.catalog_index import CatalogIndex, build_catalog_index
from app.engine.profile import derive_profile
from app.engine.semantic import Index, build_index
from app.engine.semantic import semantic_candidates as _sem_candidates
from app.identity.resolver import get_user_id
from app.identity.store import OrderStore, UserStore


# ---------------------------------------------------------------------------
# Application-level state (loaded once at startup)
# ---------------------------------------------------------------------------

class _AppState:
    gateway: LLMGateway
    catalog: list[Product]
    templates: list  # list[BundleTemplate]
    semantic_index: Index | None
    catalog_index: CatalogIndex | None


_state = _AppState()


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Load catalog + templates once; build gateway and indices from env.

    CATALOG_SOURCE env var controls the catalog data source (default: json):
      json   — read catalog.json + embeddings.json (default, fast, no AWS needed)
      dynamo — scan DynamoDB Products table at startup (friend's data engineering)
    """
    catalog_source = os.getenv("CATALOG_SOURCE", "json").lower()

    if catalog_source == "dynamo":
        from app.catalog.dynamo_source import load_from_dynamo  # noqa: PLC0415
        _state.catalog, embeddings = load_from_dynamo()
    else:
        _state.catalog = load_catalog()
        embeddings = load_embeddings()

    _state.templates = load_templates()
    _state.gateway = build_gateway()

    # Bucketed hard-filter index for fast per-slot retrieval (from mine)
    _state.catalog_index = build_catalog_index(_state.catalog)

    # In-memory semantic index from precomputed Titan embeddings (from friend)
    _state.semantic_index = build_index(_state.catalog, embeddings)
    yield


# ---------------------------------------------------------------------------
# FastAPI app
# ---------------------------------------------------------------------------

app = FastAPI(
    title="Intent-to-Commerce Engine",
    description=(
        "The intelligence layer that turns any need — typed, detected, or "
        "in-context — into a purchase-ready decision in seconds."
    ),
    version="0.1.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


# ---------------------------------------------------------------------------
# Dependency: gateway (overrideable in tests)
# ---------------------------------------------------------------------------

def get_gateway() -> LLMGateway:
    return _state.gateway


def _make_response(spec, bundle) -> IntentResponse:
    catalog_source = os.getenv("CATALOG_SOURCE", "json").lower()
    return IntentResponse(
        intent_spec=spec,
        bundle=bundle,
        catalog_source=catalog_source,
        catalog_size=len(_state.catalog),
    )


# ---------------------------------------------------------------------------
# Identity → profile resolution (P4, from friend)
# ---------------------------------------------------------------------------

def _resolve_profile(http_request: Request) -> PreferenceProfile:
    """Resolve user identity from X-User-Id header and derive a PreferenceProfile.

    Returns a NEUTRAL profile (is_neutral=True) for anonymous users or users
    with no order history — cold-start regression guard.
    """
    user_id = get_user_id(http_request)
    if user_id is None:
        return PreferenceProfile(is_neutral=True)
    orders = OrderStore.get_order_history(user_id)
    return derive_profile(orders)


# ---------------------------------------------------------------------------
# Fallback: build runtime template from entities (from mine)
# ---------------------------------------------------------------------------

def _build_template_from_entities(entities: list[str], category: str) -> BundleTemplate:
    """Build a BundleTemplate from entity names when the decomposer fails.

    Each entity becomes a slot with empty subcategory/category so the
    semantic index can find the best match across the full catalog.
    """
    slots = []
    seen_roles: set[str] = set()
    for entity in entities[:10]:
        role = entity.lower().strip().replace(" ", "_").replace("-", "_")
        if role in seen_roles or not role:
            continue
        seen_roles.add(role)
        slots.append(Slot(
            role=role,
            subcategory="",
            required=len(slots) < 4,
            category="",
            dietary_substitutions={},
        ))

    return BundleTemplate(
        template_id="dynamic_entities",
        type="kit",
        servings_base=None,
        slots=slots,
    )


# ---------------------------------------------------------------------------
# Bundle builder for LLM re-ranked single-product results
# ---------------------------------------------------------------------------

def _build_kit_bundle_from_products(spec, products: list[Product]) -> Bundle:
    """Construct a Bundle from multiple LLM-selected products (one per slot) for a kit intent."""
    import uuid as _uuid
    total = round(sum(p.price for p in products), 2)
    selected = [
        SelectedItem(
            slot=p.subcategory or p.category,
            sku=p.id,
            score=1.0,
            reasons=["LLM re-ranked: best semantic match for slot"],
            personalization_reasons=[],
        )
        for p in products
    ]
    trace = DecisionTrace(
        intent_id=spec.intent_id,
        selected=selected,
        rejected=[],
        totals=BundleTotals(
            price=total,
            budget=spec.constraints.budget_total,
            delivery_eta_min=max((p.delivery_eta_min or 0 for p in products), default=0),
            budget_exceeded=(
                spec.constraints.budget_total is not None
                and total > spec.constraints.budget_total
            ),
        ),
        constraints_satisfied=[],
        time_ms=0.0,
    )
    return Bundle(
        bundle_id=str(_uuid.uuid4()),
        intent_id=spec.intent_id,
        items=products,
        total_price=total,
        trace=trace,
        explanation=None,
    )


def _build_reranked_bundle(spec, product: Product) -> Bundle:
    """Construct a minimal Bundle from a single LLM-selected product.

    Bypasses the deterministic assembler — used only when the re-ranker
    returns a confident pick for replacement / single_item intents.
    """
    import uuid as _uuid
    trace = DecisionTrace(
        intent_id=spec.intent_id,
        selected=[SelectedItem(
            slot="item",
            sku=product.id,
            score=1.0,
            reasons=["LLM re-ranked: best semantic match for user query"],
            personalization_reasons=[],
        )],
        rejected=[],
        totals=BundleTotals(
            price=product.price,
            budget=spec.constraints.budget_total,
            delivery_eta_min=product.delivery_eta_min or 0,
            budget_exceeded=(
                spec.constraints.budget_total is not None
                and product.price > spec.constraints.budget_total
            ),
        ),
        constraints_satisfied=[],
        time_ms=0.0,
    )
    return Bundle(
        bundle_id=str(_uuid.uuid4()),
        intent_id=spec.intent_id,
        items=[product],
        total_price=product.price,
        trace=trace,
        explanation=None,
    )


def _build_empty_bundle(spec, message: str) -> Bundle:
    """Construct an HONEST empty bundle when the catalog can't fulfil the request.

    Used by the dynamic-kit path: when the per-slot LLM finds no genuinely
    matching product for ANY slot, we return this instead of falling back to the
    deterministic assembler — which would otherwise stuff each slot with the
    highest-rated / cheapest item regardless of fit (e.g. mascara in a "recipe"
    bundle).  An honest "we don't carry these items" beats a confident wrong one.
    """
    import uuid as _uuid
    trace = DecisionTrace(
        intent_id=spec.intent_id,
        selected=[],
        rejected=[],
        totals=BundleTotals(
            price=0.0,
            budget=spec.constraints.budget_total,
            delivery_eta_min=0,
            budget_exceeded=False,
        ),
        constraints_satisfied=[],
        time_ms=0.0,
    )
    return Bundle(
        bundle_id=str(_uuid.uuid4()),
        intent_id=spec.intent_id,
        items=[],
        total_price=0.0,
        trace=trace,
        explanation=message,
    )


# ---------------------------------------------------------------------------
# Core pipeline (merged: friend's profile + mine's catalog_index/entities)
# ---------------------------------------------------------------------------

def _run_pipeline(
    spec,
    gateway: LLMGateway,
    profile: PreferenceProfile | None = None,
) -> tuple[Any, Bundle]:
    """adapter output → [semantic pre-filter] → assemble → explain → (spec, bundle).

    Merged pipeline:
      1. Attempt static template selection.
         FAILURE → decomposer → entity fallback template (from mine).
      2. Semantic pre-filter:
         - If entity-based slots: per-entity pool (from mine, richer context-signal support).
         - Otherwise: standard single-query pool (friend's k=300 for kits).
      3. assemble() with catalog_index (fast bucketed retrieval, from mine)
         and profile (personalized scoring, from friend).
      4. explainer renders DecisionTrace.
      5. save_session for DynamoDB session replay (from mine).
    """
    from app.engine.assembler import select_template  # local import — avoids circular

    # Step 1: attempt static template; fall back to decomposer then entity template
    runtime_template: BundleTemplate | None = None
    try:
        select_template(spec, _state.templates)
    except ValueError:
        try:
            runtime_template = _decompose(
                spec_raw_input=spec.raw_input,
                spec_category=spec.category,
                spec_goal_type=spec.goal_type,
                gateway=gateway,
            )
        except (DecompositionError, Exception):
            entities = spec.attributes.get("entities") or []
            if entities:
                runtime_template = _build_template_from_entities(entities, spec.category)
            else:
                runtime_template = None

    # Step 2: optional semantic pre-filter
    semantic_pool: list[Product] | None = None
    index = getattr(_state, "semantic_index", None)
    if index is not None and len(index.products) > 0 and hasattr(gateway, "embed"):
        try:
            from app.retrieval.query_cache import get_or_embed  # noqa: PLC0415

            entities = spec.attributes.get("entities") or []
            # Use per-entity pooling whenever a non-empty entity list is available.
            # This covers both the context-signal path (calendar / magic-link) where
            # the context engine already extracted specific items, and the
            # dynamic_entities fallback template path.  Previously this was gated on
            # template_id == "dynamic_entities", which silently skipped entity pooling
            # when the decomposer succeeded and produced template_id="dynamic".
            if entities:
                # Per-entity pooling: embed each entity separately and union the results.
                # k=15 per entity gives broad coverage while staying fast.
                combined_pool: dict[str, Product] = {}
                for entity in entities[:10]:
                    try:
                        vec = get_or_embed(entity, gateway.embed)
                        matches = _sem_candidates(vec, k=15, index=index)
                        for p in matches:
                            combined_pool[p.id] = p
                    except Exception:  # noqa: BLE001
                        pass
                if combined_pool:
                    semantic_pool = list(combined_pool.values())

            if semantic_pool is None:
                # Standard pooling (friend's approach: k=300 for kit/recipe)
                query_text = spec.raw_input or spec.attributes.get("dish", "") or spec.category
                query_vector = get_or_embed(query_text, gateway.embed)
                k = 300 if spec.goal_type in ("kit", "recipe") else 100
                semantic_pool = _sem_candidates(query_vector, k=k, index=index)
        except Exception:  # noqa: BLE001
            semantic_pool = None

    # Step 3a: LLM re-ranker for replacement / single_item intents.
    # Instead of relying on subcategory hard-filters (which break when catalog
    # coverage is poor or subcategory extraction is imprecise), pass the top
    # semantic candidates directly to the LLM and let it pick the best match.
    # Falls back to the deterministic assembler if re-ranker returns None.
    reranked_bundle: Bundle | None = None
    if spec.goal_type in ("replacement", "single_item") and semantic_pool:
        try:
            from app.ai.reranker import rerank as _rerank  # noqa: PLC0415
            # Category-level pre-filter so the LLM only sees plausible products
            category_candidates = (
                [p for p in semantic_pool if p.category == spec.category]
                if spec.category
                else semantic_pool
            )
            picked = _rerank(
                query=spec.raw_input or spec.category,
                candidates=category_candidates,
                gateway=gateway,
            )
            if picked is not None:
                reranked_bundle = _build_reranked_bundle(spec, picked)
        except Exception:  # noqa: BLE001
            reranked_bundle = None  # fall through to deterministic path

    if reranked_bundle is not None:
        bundle = reranked_bundle

    elif (
        spec.goal_type == "kit"
        and runtime_template is not None
        and runtime_template.template_id == "dynamic"
        and index is not None
    ):
        # Step 3b-kit: per-slot LLM pipeline for calendar / magic-link kits.
        # The decomposer often assigns wrong subcategories, so we bypass the
        # subcategory hard-filter entirely and instead:
        #   for each slot → embed(slot_query) → top-25 semantic candidates
        #                 → category filter only → LLM picks best product
        #
        # Two outcomes are deliberately kept SEPARATE:
        #   (a) infrastructure failure (import / unexpected exception) → it is
        #       acceptable to fall back to the deterministic assembler.
        #   (b) the pipeline ran fine but the catalog has no genuinely matching
        #       product for ANY slot → DECLINE HONESTLY with an empty bundle.
        #       We must NOT fall back to the assembler here: it would stuff every
        #       slot with the highest-rated / cheapest item regardless of fit
        #       (the "mascara in a recipe bundle" failure).  The per-slot reranker
        #       already enforces a relevance floor, so "no picks" means "we don't
        #       stock this" — and an honest empty result beats a confident wrong one.
        per_slot_picks: list[Product] = []
        pipeline_ok = True
        try:
            from app.ai.reranker import rerank as _rerank          # noqa: PLC0415
            from app.retrieval.query_cache import get_or_embed as _embed  # noqa: PLC0415

            seen_ids: set[str] = set()

            for slot in runtime_template.slots:
                # Prefer the decomposer's per-slot semantic_need — it is a short,
                # unique description written specifically for retrieval (e.g.
                # "birthday candles to put on a cake").  Falling back to raw_input +
                # role would make every slot's query ~90% identical (the shared
                # raw_input prefix drowns out the one discriminating word), so all
                # slots would retrieve nearly the same products.
                slot_role_text = slot.role.replace("_", " ")
                if slot.semantic_need.strip():
                    slot_query = slot.semantic_need.strip()
                else:
                    slot_query = f"{spec.raw_input} — {slot_role_text}"
                try:
                    vec = _embed(slot_query, gateway.embed)
                    candidates = _sem_candidates(vec, k=25, index=index)
                except Exception:  # noqa: BLE001
                    continue

                # Category-level filter only (skip subcategory — decomposer often gets it wrong)
                if slot.category:
                    candidates = [p for p in candidates if p.category == slot.category]

                # Exclude products already picked for earlier slots
                candidates = [p for p in candidates if p.id not in seen_ids]

                if not candidates:
                    continue

                picked = _rerank(
                    query=slot_query,
                    candidates=candidates,
                    gateway=gateway,
                )
                if picked:
                    per_slot_picks.append(picked)
                    seen_ids.add(picked.id)

        except Exception:  # noqa: BLE001
            # (a) infrastructure failure — deterministic fallback is acceptable
            pipeline_ok = False

        if not pipeline_ok:
            bundle = assemble(
                spec,
                _state.catalog,
                _state.templates,
                semantic_pool=semantic_pool,
                runtime_template=runtime_template,
                profile=profile,
                catalog_index=getattr(_state, "catalog_index", None),
            )
        elif per_slot_picks:
            # Genuine matches (each already passed the reranker relevance floor).
            # May be a partial bundle if some slots could not be filled — that is
            # honest: we show only what genuinely matched.
            bundle = (
                _build_reranked_bundle(spec, per_slot_picks[0])
                if len(per_slot_picks) == 1
                else _build_kit_bundle_from_products(spec, per_slot_picks)
            )
        else:
            # (b) pipeline ran, but nothing in the catalog matched — decline honestly
            bundle = _build_empty_bundle(
                spec,
                "We couldn't find products in our catalog that match this request. "
                "This store carries items like electronics, home, office, outdoor, "
                "and gaming gear — try a page about one of those.",
            )

    else:
        # Step 3b: deterministic engine with profile (friend) + catalog_index (mine)
        bundle = assemble(
            spec,
            _state.catalog,
            _state.templates,
            semantic_pool=semantic_pool,
            runtime_template=runtime_template,
            profile=profile,
            catalog_index=getattr(_state, "catalog_index", None),
        )

    # Step 4: explanation grounded in trace only (INV-04).
    # Skip ONLY when the bundle already carries an explanation — that is the
    # honest empty-decline bundle, whose human-readable message must survive and
    # which has nothing for the LLM explainer to describe.  All other bundles
    # (including empty assembler results) keep the original behaviour.
    if bundle.explanation is None:
        explanation = explain(bundle.trace, gateway)
        bundle = bundle.model_copy(update={"explanation": explanation})

    # Step 5: persist to DynamoDB Sessions (fire-and-forget, mine's feature)
    save_session(spec, bundle)

    return spec, bundle


# ---------------------------------------------------------------------------
# POST /intent
# ---------------------------------------------------------------------------

@app.post("/intent", response_model=IntentResponse)
def post_intent(
    request: IntentRequest,
    http_request: Request,
    gateway: LLMGateway = Depends(get_gateway),
) -> IntentResponse:
    """Convert any intent source to a personalized purchase-ready bundle.

    Personalization (P4): resolves user_id from X-User-Id header,
    derives a PreferenceProfile from purchase history, and passes it into the
    engine scoring path. Anonymous requests receive a neutral profile.
    """
    profile = _resolve_profile(http_request)

    if request.source == "typed":
        if not request.raw_input:
            raise HTTPException(status_code=422, detail="raw_input required for source='typed'")
        spec = typed_adapter.to_intent(request.raw_input, gateway=gateway)

    elif request.source == "page":
        content = request.html or request.url
        if not content:
            raise HTTPException(status_code=422, detail="html or url required for source='page'")
        spec = page_adapter.to_intent(content, gateway=gateway)

    elif request.source == "ambient":
        if not request.event:
            raise HTTPException(status_code=422, detail="event required for source='ambient'")
        try:
            spec = ambient_adapter.to_intent(request.event)
        except UnknownEventTypeError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    else:
        raise HTTPException(status_code=422, detail=f"Unknown source: {request.source!r}")

    spec, bundle = _run_pipeline(spec, gateway, profile=profile)
    return _make_response(spec, bundle)


# ---------------------------------------------------------------------------
# POST /intent/context-signal  (from mine — magic link + calendar)
# ---------------------------------------------------------------------------

@app.post("/intent/context-signal", response_model=IntentResponse)
def post_context_signal(
    request: ContextSignalRequest,
    http_request: Request,
    gateway: LLMGateway = Depends(get_gateway),
) -> IntentResponse:
    """Convert a pre-extracted context engine signal into a personalized bundle.

    Accepts the structured output of the context engine (magic link or calendar
    intent). Skips LLM intent extraction — context engine already did it.
    Personalization applies when X-User-Id is present.
    """
    profile = _resolve_profile(http_request)
    spec = context_signal_adapter.to_intent(request)
    spec, bundle = _run_pipeline(spec, gateway, profile=profile)
    return _make_response(spec, bundle)


# ---------------------------------------------------------------------------
# POST /ambient/simulate
# ---------------------------------------------------------------------------

@app.post("/ambient/simulate", response_model=IntentResponse)
def post_ambient_simulate(
    event: dict,
    http_request: Request,
    gateway: LLMGateway = Depends(get_gateway),
) -> IntentResponse:
    """Accept a canned ambient event dict and run the full pipeline.

    Personalization applies when X-User-Id header is present.
    """
    profile = _resolve_profile(http_request)

    try:
        spec = ambient_adapter.to_intent(event)
    except UnknownEventTypeError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    spec, bundle = _run_pipeline(spec, gateway, profile=profile)
    return _make_response(spec, bundle)


# ---------------------------------------------------------------------------
# POST /confirm  (mock — INV-08)
# ---------------------------------------------------------------------------

class ConfirmRequest(BaseModel):  # override the contracts version to add bundle_items
    """Payload for POST /confirm — includes bundle items for order recording."""
    bundle_id: str
    bundle_items: list[dict] = []   # items array from bundle.items — sent by frontend


@app.post("/confirm", response_model=ConfirmResponse)
def post_confirm(request: ConfirmRequest, http_request: Request) -> ConfirmResponse:
    """Flip a bundle to a mock order and record it in the OrderStore.

    Receives bundle_items from the frontend (the frontend already has the full
    bundle object) so this endpoint never depends on session storage being enabled.
    No real payment or fulfilment (INV-08).
    """
    import datetime as _dt  # noqa: PLC0415
    import uuid as _uuid     # noqa: PLC0415
    from app.contracts.models import Order, OrderItem  # noqa: PLC0415

    user_id = get_user_id(http_request)

    if user_id and request.bundle_items:
        try:
            order_items = []
            for item in request.bundle_items:
                order_items.append(OrderItem(
                    product_id=item.get("id", "unknown"),
                    title=item.get("title", "Unknown Product"),
                    brand=item.get("attributes", {}).get("brand") or None,
                    category=item.get("category", "general"),
                    subcategory=item.get("subcategory", "general"),
                    price=float(item.get("price", 0)),
                    rating=float(item.get("rating", 4.0)),
                ))
            if order_items:
                new_order = Order(
                    order_id=f"ord_{_uuid.uuid4().hex[:8]}",
                    user_id=user_id,
                    timestamp=_dt.datetime.utcnow().isoformat() + "Z",
                    items=order_items,
                )
                OrderStore.add_order(new_order)
        except Exception as exc:  # noqa: BLE001
            import logging  # noqa: PLC0415
            logging.getLogger(__name__).warning("order_save_failed: %s", exc)
            # Non-fatal — confirm still succeeds even if order recording fails

    return ConfirmResponse(status="confirmed", eta="30 min")


# ---------------------------------------------------------------------------
# GET /session/{bundle_id}  (from mine — DynamoDB session replay)
# ---------------------------------------------------------------------------

@app.get("/session/{bundle_id}")
def get_bundle_session(bundle_id: str) -> dict:
    """Retrieve a previously completed bundle + intent spec by bundle_id.

    Returns 404 when the session does not exist or SESSION_STORE is disabled.
    """
    data = get_session(bundle_id)
    if data is None:
        raise HTTPException(
            status_code=404,
            detail=f"Session '{bundle_id}' not found. "
                   "Session storage may be disabled (SESSION_STORE=none) "
                   "or the bundle has expired (TTL 24h).",
        )
    return data


# ---------------------------------------------------------------------------
# GET /me/profile  (P4, from friend)
# ---------------------------------------------------------------------------

@app.get("/me/profile", response_model=ProfileResponse)
def get_me_profile(http_request: Request) -> ProfileResponse:
    """Return the derived PreferenceProfile for the active user.

    Returns 404 when no X-User-Id header is present.
    """
    user_id = get_user_id(http_request)
    if user_id is None:
        raise HTTPException(
            status_code=404,
            detail="No X-User-Id header — anonymous users have no profile.",
        )
    orders = OrderStore.get_order_history(user_id)
    profile = derive_profile(orders)
    return ProfileResponse(user_id=user_id, profile=profile)


# ---------------------------------------------------------------------------
# GET /me/orders  (P4, from friend)
# ---------------------------------------------------------------------------

@app.get("/me/orders", response_model=OrdersResponse)
def get_me_orders(http_request: Request) -> OrdersResponse:
    """Return the purchase history for the active user.

    Returns 404 when no X-User-Id header is present.
    """
    user_id = get_user_id(http_request)
    if user_id is None:
        raise HTTPException(
            status_code=404,
            detail="No X-User-Id header — anonymous users have no order history.",
        )
    orders = OrderStore.get_order_history(user_id)
    return OrdersResponse(user_id=user_id, orders=orders)


# ---------------------------------------------------------------------------
# GET /catalog  (debug)
# ---------------------------------------------------------------------------

@app.get("/catalog", response_model=list[Product])
def get_catalog() -> list[Product]:
    """Return the full in-memory catalog (debug endpoint)."""
    return _state.catalog


# ---------------------------------------------------------------------------
# Auth request/response models (P6 / P8)
# ---------------------------------------------------------------------------

class GoogleAuthRequest(BaseModel):
    """Payload for POST /auth/google."""
    id_token: str


class GoogleAuthResponse(BaseModel):
    """Response from POST /auth/google."""
    user_id: str
    display_name: str
    email: str
    picture: str | None = None


class AuthMeResponse(BaseModel):
    """Response from GET /auth/me."""
    user_id: str
    display_name: str
    email: str
    picture: str | None = None
    source: str = "unknown"  # "google" | "x-user-id" | "seed"


class EmailAuthRequest(BaseModel):
    """Payload for POST /auth/signup and POST /auth/login."""
    email: str
    password: str
    display_name: str | None = None  # required for signup, ignored for login


class EmailAuthResponse(BaseModel):
    """Response from POST /auth/signup and POST /auth/login."""
    user_id: str
    display_name: str
    email: str
    token: str


# ---------------------------------------------------------------------------
# POST /auth/signup  (P8 — email/password auth)
# ---------------------------------------------------------------------------

def _make_demo_token(user_id: str) -> str:
    """Build a simple demo opaque token: base64url(user_id:timestamp).

    NOT cryptographic — sufficient for a hackathon demo.
    """
    import base64 as _b64  # noqa: PLC0415
    import time as _time  # noqa: PLC0415
    payload = f"{user_id}:{int(_time.time())}".encode("utf-8")
    return _b64.urlsafe_b64encode(payload).rstrip(b"=").decode("ascii")


@app.post("/auth/signup", response_model=EmailAuthResponse)
def post_auth_signup(request: EmailAuthRequest) -> EmailAuthResponse:
    """Register a new user with email/password.

    Hashes the password with hashlib.sha256.  The user_id is derived as
    'user_' + md5(email.lower())[:12].  Returns a demo Bearer token.
    Returns 409 if the email is already registered.
    """
    import hashlib as _hl  # noqa: PLC0415

    email_norm = request.email.lower().strip()
    if not email_norm or not request.password:
        raise HTTPException(status_code=422, detail="email and password are required.")

    # Check for existing account
    existing = UserStore.get_user_by_email(email_norm)
    if existing is not None:
        raise HTTPException(status_code=409, detail="An account with that email already exists.")

    # Derive deterministic user_id from email
    user_id = "user_" + _hl.md5(email_norm.encode()).hexdigest()[:12]

    password_hash = _hl.sha256(request.password.encode()).hexdigest()
    display_name = (request.display_name or "").strip() or email_norm.split("@")[0]

    user = User(
        user_id=user_id,
        email=email_norm,
        display_name=display_name,
        explicit_prefs={"password_hash": password_hash},
    )
    UserStore.upsert_user(user)

    token = _make_demo_token(user_id)
    return EmailAuthResponse(
        user_id=user_id,
        display_name=display_name,
        email=email_norm,
        token=token,
    )


# ---------------------------------------------------------------------------
# POST /auth/login  (P8 — email/password auth)
# ---------------------------------------------------------------------------

@app.post("/auth/login", response_model=EmailAuthResponse)
def post_auth_login(request: EmailAuthRequest) -> EmailAuthResponse:
    """Authenticate an existing user with email/password.

    Returns 401 if credentials are wrong.
    """
    import hashlib as _hl  # noqa: PLC0415

    email_norm = request.email.lower().strip()
    user = UserStore.get_user_by_email(email_norm)
    if user is None:
        raise HTTPException(status_code=401, detail="Invalid email or password.")

    password_hash = _hl.sha256(request.password.encode()).hexdigest()
    stored_hash = (user.explicit_prefs or {}).get("password_hash", "")

    if not stored_hash or password_hash != stored_hash:
        raise HTTPException(status_code=401, detail="Invalid email or password.")

    token = _make_demo_token(user.user_id)
    return EmailAuthResponse(
        user_id=user.user_id,
        display_name=user.display_name,
        email=user.email,
        token=token,
    )


# ---------------------------------------------------------------------------
# POST /auth/logout  (P8 — stateless, just acks)
# ---------------------------------------------------------------------------

@app.post("/auth/logout")
def post_auth_logout() -> dict:
    """Stateless logout — token invalidation is client-side for this demo."""
    return {"status": "ok"}


# ---------------------------------------------------------------------------
# POST /auth/google  (P6)
# ---------------------------------------------------------------------------

@app.post("/auth/google", response_model=GoogleAuthResponse)
def post_auth_google(request: GoogleAuthRequest) -> GoogleAuthResponse:
    """Verify a Google ID token and upsert the user into the identity store.

    On success returns the user's stable user_id (Google sub), display name,
    email, and profile picture URL.  The user_id from this response should be
    used as the identity for subsequent API calls via Authorization: Bearer.
    """
    from app.identity.google_auth import GOOGLE_CLIENT_ID, verify_google_token  # noqa: PLC0415

    if not GOOGLE_CLIENT_ID:
        raise HTTPException(
            status_code=503,
            detail=(
                "Google Sign-In is not configured. "
                "Set the GOOGLE_CLIENT_ID environment variable."
            ),
        )

    payload = verify_google_token(request.id_token)
    if payload is None:
        raise HTTPException(
            status_code=401,
            detail="Invalid or expired Google ID token.",
        )

    user_id: str = payload["sub"]
    email: str = payload.get("email", "")
    display_name: str = payload.get("name", email or user_id)
    picture: str | None = payload.get("picture")

    user = User(
        user_id=user_id,
        email=email,
        display_name=display_name,
        explicit_prefs={"picture": picture} if picture else None,
    )
    UserStore.upsert_user(user)

    return GoogleAuthResponse(
        user_id=user_id,
        display_name=display_name,
        email=email,
        picture=picture,
    )


# ---------------------------------------------------------------------------
# GET /auth/me  (P6)
# ---------------------------------------------------------------------------

@app.get("/auth/me", response_model=AuthMeResponse)
def get_auth_me(http_request: Request) -> AuthMeResponse:
    """Return the current user's identity information.

    Resolves identity from Authorization: Bearer <token> or X-User-Id header.
    Returns 401 when neither is present.
    """
    headers = http_request.headers

    # Check which source was used
    auth_header = headers.get("Authorization") or headers.get("authorization") or ""
    x_user_id = headers.get("X-User-Id") or headers.get("x-user-id") or ""

    user_id = get_user_id(http_request)
    if user_id is None:
        raise HTTPException(
            status_code=401,
            detail="Not authenticated. Provide Authorization: Bearer <token> or X-User-Id header.",
        )

    # Determine source
    source = "seed"
    if auth_header.startswith("Bearer "):
        source = "google"
    elif x_user_id:
        source = "x-user-id"

    # Look up user record
    user = UserStore.get_user(user_id)
    if user is None:
        # Google user not yet upserted (e.g. token valid but not registered)
        return AuthMeResponse(
            user_id=user_id,
            display_name=user_id,
            email="",
            picture=None,
            source=source,
        )

    picture: str | None = None
    if user.explicit_prefs and isinstance(user.explicit_prefs, dict):
        picture = user.explicit_prefs.get("picture")

    return AuthMeResponse(
        user_id=user.user_id,
        display_name=user.display_name,
        email=user.email,
        picture=picture,
        source=source,
    )


# ---------------------------------------------------------------------------
# GET /me/recommendations  (P7)
# ---------------------------------------------------------------------------

@app.get("/me/recommendations", response_model=IntentResponse)
def get_me_recommendations(http_request: Request) -> IntentResponse:
    """Return a personalized recommendation bundle for the active user.

    Resolves the user's PreferenceProfile from order history and generates a
    deterministic recommendation bundle using the existing engine pipeline.
    No LLM is called — fully deterministic.

    For anonymous/guest users, returns a 'Popular picks' bundle (cold-start).
    """
    user_id = get_user_id(http_request)

    if user_id is None:
        profile = PreferenceProfile(is_neutral=True)
    else:
        orders = OrderStore.get_order_history(user_id)
        profile = derive_profile(orders)

    from app.engine.recommendations import generate as _gen_recommendations  # noqa: PLC0415

    bundle = _gen_recommendations(_state.catalog, _state.templates, profile)

    # Build a minimal IntentSpec to satisfy the response model
    import uuid as _uuid  # noqa: PLC0415
    from app.contracts.models import Constraints  # noqa: PLC0415

    top_category = ""
    raw_input = "Popular picks for you"
    if not profile.is_neutral and profile.category_affinity:
        top_category = max(
            profile.category_affinity,
            key=lambda k: profile.category_affinity[k],
        )
        raw_input = f"Recommended {top_category} items based on your history"

    from app.contracts.models import IntentSpec  # noqa: PLC0415
    spec = IntentSpec(
        intent_id=bundle.intent_id,
        source="typed",
        raw_input=raw_input,
        goal_type="kit",
        category=top_category or "general",
        attributes={"recommendation": True},
        constraints=Constraints(),
    )

    catalog_source = os.getenv("CATALOG_SOURCE", "json").lower()
    return IntentResponse(
        intent_spec=spec,
        bundle=bundle,
        catalog_source=catalog_source,
        catalog_size=len(_state.catalog),
    )


# ---------------------------------------------------------------------------
# GET /health
# ---------------------------------------------------------------------------

@app.get("/health")
def health() -> dict:
    catalog_source = os.getenv("CATALOG_SOURCE", "json").lower()
    session_store = os.getenv("SESSION_STORE") or ("dynamo" if catalog_source == "dynamo" else "none")
    return {
        "status": "ok",
        "catalog_size": len(_state.catalog),
        "catalog_source": catalog_source,
        "session_store": session_store,
        "semantic_index_size": len(_state.semantic_index.products) if _state.semantic_index else 0,
    }


# ---------------------------------------------------------------------------
# Lambda handler (Mangum)
# ---------------------------------------------------------------------------

try:
    from mangum import Mangum
    handler = Mangum(app)
except ImportError:
    handler = None  # type: ignore[assignment]
