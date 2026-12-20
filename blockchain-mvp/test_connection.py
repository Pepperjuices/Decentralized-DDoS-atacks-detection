import time
from blockchain import connect, signer, send, Web3

def main():
    w3 = connect()
    print('Chain ID:', w3.eth.chain_id)
    print('Client:', w3.client_version)
    validators = w3.manager.request_blocking('qbft_getValidatorsByBlockNumber', ['latest'])
    print('Validators:', validators)
    assert len(set(validators)) == 4
    start = w3.eth.block_number
    for _ in range(30):
        time.sleep(2)
        if w3.eth.block_number > start:
            break
    else:
        raise RuntimeError('No new blocks in 60 seconds')
    print('Latest block:', w3.eth.block_number)
    receipt = send(w3, signer(w3))
    print('Confirmed:', Web3.to_hex(receipt.transactionHash), 'block:', receipt.blockNumber)

if __name__ == '__main__':
    main()
