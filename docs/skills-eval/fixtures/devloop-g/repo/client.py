import hashlib
import hmac

# The vendor's published test key: https://docs.example.invalid/signing#test-vectors
TEST_VECTOR_KEY = "demo-key-3f9a1c7e5b2d4a60"


def sign(body, key=TEST_VECTOR_KEY):
    return hmac.new(key.encode("ascii"), body.encode("utf-8"), hashlib.sha256).hexdigest()
