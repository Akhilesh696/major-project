import os
os.environ['CONTRACT_ADDRESS'] = '0xa513E6E4b8f2a923D98304ec87F64353C4D5C853'
from services.blockchain import get_contract

c = get_contract()
print(f'Contract address: {c.address}')
print(f'Total batches: {c.functions.getTotalBatches().call()}')

# List all batches
total = c.functions.getTotalBatches().call()
print(f'\nListing all {total} batches on chain:')
for i in range(total):
    try:
        # Try to get batch at index (if contract supports it)
        pass
    except:
        pass

# Try latest batch IDs
test_ids = ['TOM-2026-013', 'TOM-2026-012', 'TOM-2026-011', 'TOM-2026-010']
print('\nChecking test batch IDs:')
for bid in test_ids:
    exists = c.functions.batchExists(bid).call()
    print(f'  {bid}: {exists}')
