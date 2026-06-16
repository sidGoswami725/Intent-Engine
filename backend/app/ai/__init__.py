"""app.ai — LLMGateway and AI edge components (IntentExtractor, PageRecipeExtractor, Explainer).

Responsibility : wrap LLM provider calls; extract structured IntentSpec from raw input;
                 render DecisionTrace into natural-language explanation.
MUST NOT       : select products, set prices, or mutate the DecisionTrace it receives.
                 The Explainer MUST receive only a DecisionTrace — never raw catalog data.
"""
