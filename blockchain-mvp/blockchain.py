import json
import os
import re
from pathlib import Path
from urllib.parse import urlparse
from dotenv import load_dotenv
from web3 import Web3
from web3.middleware import ExtraDataToPOAMiddleware

ROOT = Path(__file__).resolve().parent
load_dotenv(ROOT / '.env')

class BlockchainError(RuntimeError):
    pass

def connect(url=None):
    url = url or os.getenv('BESU_RPC_URL', 'http://127.0.0.1:8545')
    parsed = urlparse(url)

    if parsed.scheme != 'http' or parsed.hostname not in ('127.0.0.1', 'localhost', '::1') or parsed.username or parsed.password:
        raise BlockchainError('Only local HTTP RPC is supported')
    
    w3 = Web3(Web3.HTTPProvider(url, request_kwargs={'timeout': 5}))
    w3.middleware_onion.inject(ExtraDataToPOAMiddleware, layer=0)
    
    if not w3.is_connected():
        raise BlockchainError('Besu RPC unavailable')
    
    return w3

def signer(w3):
    key = os.getenv('BESU_PRIVATE_KEY')
    if not key:
        raise BlockchainError('Set BESU_PRIVATE_KEY in .env')
    return w3.eth.account.from_key(key)

def send(w3, account, action=None):
    params = {
        'from': account.address,
        'nonce': w3.eth.get_transaction_count(account.address, 'pending'),
        'chainId': w3.eth.chain_id,
        'gasPrice': w3.eth.gas_price
    }
    
    if action is None:
        tx = dict(params, to=account.address, value=0, gas=21000)
    else:
        tx = action.build_transaction(params)

    signed = account.sign_transaction(tx)
    tx_hash = w3.eth.send_raw_transaction(signed.raw_transaction)
    
    try:
        receipt = w3.eth.wait_for_transaction_receipt(tx_hash, timeout=90) # 1,5 минуты на подтверждение транзакции
    except Exception as exc:
        raise BlockchainError(f'Transaction submitted: {Web3.to_hex(tx_hash)}; confirmation uncertain; do not retry blindly') from exc
    
    if receipt.status != 1:
        raise BlockchainError(f'Transaction reverted: {Web3.to_hex(tx_hash)}')
    
    return receipt

def normalize_hash(value): # Проверка формата SHA-256
    if isinstance(value, str):
        value = value.removeprefix('0x')
        if not re.fullmatch(r'[0-9a-fA-F]{64}', value):
            raise ValueError('Expected 64 hexadecimal characters')
        value = bytes.fromhex(value)
    if not isinstance(value, bytes) or len(value) != 32:
        raise ValueError('Expected exactly 32 bytes')
    return value

def contract(w3):
    config = json.loads((ROOT / 'deployment.json').read_text())
    if config['chain_id'] != w3.eth.chain_id or config['genesis_hash'] != Web3.to_hex(w3.eth.get_block(0).hash):
        raise BlockchainError('Deployment belongs to another network')
    address = Web3.to_checksum_address(config['address'])
    if not w3.eth.get_code(address):
        raise BlockchainError('Contract not found; check deployment and volumes')
    return w3.eth.contract(address=address, abi=config['abi'])

def register_audit(file_hash, report_hash): # Возвращает audit_if, хэш транзакции и номер блока
    f, r = normalize_hash(file_hash), normalize_hash(report_hash)
    try:
        w3 = connect()
        c = contract(w3)
        receipt = send(w3, signer(w3), c.functions.registerAudit(f, r))
        events = c.events.AuditRegistered().process_receipt(receipt)
        if len(events) != 1:
            raise BlockchainError('Expected one AuditRegistered event')
        return {'audit_id': int(events[0]['args']['auditId']), 'transaction_hash': Web3.to_hex(receipt.transactionHash), 'block_number': receipt.blockNumber}
    except BlockchainError:
        raise
    except Exception as exc:
        raise BlockchainError(f'Audit registration failed ({type(exc).__name__})') from exc

def get_audit(audit_id):
    if not isinstance(audit_id, int) or isinstance(audit_id, bool) or audit_id < 1:
        raise ValueError('Expected a positive integer audit_id')
    try:
        w3 = connect()
        f, r = contract(w3).functions.getAudit(audit_id).call()
        return {'file_hash': bytes(f).hex(), 'report_hash': bytes(r).hex()}
    except BlockchainError:
        raise
    except Exception as exc:
        raise BlockchainError(f'Audit read failed ({type(exc).__name__})') from exc
