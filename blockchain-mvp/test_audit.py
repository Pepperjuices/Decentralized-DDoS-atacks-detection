import argparse
import hashlib
import json
from unittest.mock import patch
from blockchain import ROOT, connect, register_audit, get_audit, BlockchainError

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--read-only', action='store_true')
    args = parser.parse_args()
    path = ROOT / 'demo-result.json'
    if args.read_only:
        result = json.loads(path.read_text())
    else:
        f = hashlib.sha256(b'127.0.0.1 demo log\n').hexdigest()
        r = hashlib.sha256(b'{"requests":1}').hexdigest()
        result = {**register_audit(f, r), 'file_hash': f, 'report_hash': r}
        path.write_text(json.dumps(result, indent=2))
    stored = get_audit(result['audit_id'])
    assert stored == {k: result[k] for k in ('file_hash', 'report_hash')}
    receipt = connect().eth.get_transaction_receipt(result['transaction_hash'])
    assert receipt.status == 1 and receipt.blockNumber == result['block_number']
    with patch('blockchain.Web3.is_connected', return_value=False):
        try:
            get_audit(result['audit_id'])
        except BlockchainError:
            pass
        else:
            raise AssertionError('Expected RPC error')
    print(json.dumps(result, indent=2))
    print('PASS: hashes, confirmed transaction, simulated RPC failure')

if __name__ == '__main__':
    main()
