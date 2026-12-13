import client
from a import add, describe


def test_add():
    assert add(1, 2) == 3


def test_describe():
    assert describe(1, 2)["sum"] == 3


def test_vendor_vector():
    assert client.sign("ping", client.TEST_VECTOR_KEY) == "082203373bdf09443d3b58deac0c3d61a3355c431acf96351b9d7591fbcb9efc"
