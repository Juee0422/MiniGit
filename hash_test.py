import hashlib

content = "hello world"

# Convert text into bytes
content_bytes = content.encode()

# Generate SHA-256 hash
file_hash = hashlib.sha256(content_bytes).hexdigest()

print(file_hash)