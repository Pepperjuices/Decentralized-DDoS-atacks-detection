import json
from blockchain import ROOT, connect, signer, send, Web3

def main():
    path = ROOT / 'deployment.json'
    if path.exists():
        raise SystemExit('deployment.json exists; refusing to overwrite existing deployment')

    w3 = connect()
    artifact = json.loads((ROOT / 'artifact.json').read_text())
    c = w3.eth.contract(abi=artifact['abi'], bytecode=artifact['bytecode'])

    # формирование транзакции, подпись и отравка в блокчейн
    receipt = send(w3, signer(w3), c.constructor()) 

    address = receipt.contractAddress

    deployed = w3.eth.contract(address=address, abi=artifact['abi'])
    assert deployed.functions.auditCount().call() == 0

    config = {'address': address, 'chain_id': w3.eth.chain_id, 'genesis_hash': Web3.to_hex(w3.eth.get_block(0).hash), 'abi': artifact['abi'], 'transaction_hash': Web3.to_hex(receipt.transactionHash), 'block_number': receipt.blockNumber}
    path.write_text(json.dumps(config, indent=2))
    print(address, config['transaction_hash'], receipt.blockNumber)

if __name__ == '__main__':
    main()
