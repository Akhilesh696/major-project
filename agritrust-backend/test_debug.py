import os
os.environ['CONTRACT_ADDRESS'] = '0xa513E6E4b8f2a923D98304ec87F64353C4D5C853'
from services.blockchain import get_contract, get_batch_from_chain

c = get_contract()
print(f'Contract address: {c.address}')
print(f'Total batches: {c.functions.getTotalBatches().call()}')
print(f'Batch exists TOM-2026-012: {c.functions.batchExists("TOM-2026-012").call()}')
print(f'\nget_batch_from_chain result:')
result = get_batch_from_chain("TOM-2026-012")
print(result)
