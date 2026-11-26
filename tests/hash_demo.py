
import hashlib

message1 = b"atac"
message2 = b"ATac"

hash1 = hashlib.sha256(message1).digest()
hash2 = hashlib.sha256(message2).digest()

different_bits = sum(
    (a ^ b).bit_count()
    for a, b in zip(hash1, hash2)
)

print("Message 1:", message1)
print("Message 2:", message2)

print("SHA-256 (1):", hash1.hex())
print("SHA-256 (2):", hash2.hex())

print("Different bits:", different_bits)
print("Difference:", different_bits / 256 * 100, "%")
