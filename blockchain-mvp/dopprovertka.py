from blockchain import connect, contract

w3 = connect()
c = contract(w3)

print("Contract:", c.address)

print("Chain ID:", w3.eth.chain_id)

print("Block:", w3.eth.block_number)

print("Bytecode size:", len(w3.eth.get_code(c.address)))

print("Audit count:", c.functions.auditCount().call())
