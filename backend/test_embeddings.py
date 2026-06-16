import json, numpy as np

emb = json.load(open('app/catalog/embeddings.json'))

def cos(a, b):
    a, b = np.array(a), np.array(b)
    return float(np.dot(a, b) / (np.linalg.norm(a) * np.linalg.norm(b)))

pp = cos(emb['sku_pasta_barilla_penne_500g'], emb['sku_pasta_spaghetti_500g'])
pc = cos(emb['sku_pasta_barilla_penne_500g'], emb['sku_charger_96w_usbc'])
cc = cos(emb['sku_charger_96w_usbc'],         emb['sku_cable_usbc_2m'])

print(f'pasta↔pasta   = {pp:.4f}')
print(f'pasta↔charger = {pc:.4f}')
print(f'charger↔cable = {cc:.4f}')
print()
print('Ordering checks (what actually matters for retrieval):')
print(f'  pasta↔pasta > pasta↔charger  : {pp > pc}  ({pp:.4f} > {pc:.4f})')
print(f'  charger↔cable > pasta↔charger: {cc > pc}  ({cc:.4f} > {pc:.4f})')