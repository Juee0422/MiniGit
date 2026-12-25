
import hashlib

message = b"Hello MiniGit"

result = hashlib.sha256(message).hexdigest()

print(result)

