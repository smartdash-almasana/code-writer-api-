import asyncio
from fastapi.testclient import TestClient
from main import app

client = TestClient(app)

def test_valid_path():
    response = client.post(
        "/write-file-sandbox",
        json={"path": "test_folder/test_file.txt", "content": "Hello, Sandbox!"}
    )
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "success"
    assert "test_folder/test_file.txt" in data["final_path"]
    assert data["bytes_written"] > 0
    print("Valid path test passed")

def test_absolute_path():
    response = client.post(
        "/write-file-sandbox",
        json={"path": "/etc/passwd", "content": "hacked"}
    )
    assert response.status_code == 400
    print("Absolute path test passed")

def test_traversal_path():
    response = client.post(
        "/write-file-sandbox",
        json={"path": "../outside.txt", "content": "hacked"}
    )
    assert response.status_code == 400
    print("Traversal path test passed")

def test_sneaky_traversal_path():
    response = client.post(
        "/write-file-sandbox",
        json={"path": "valid_folder/../../outside.txt", "content": "hacked"}
    )
    assert response.status_code == 400
    print("Sneaky traversal path test passed")

if __name__ == "__main__":
    test_valid_path()
    test_absolute_path()
    test_traversal_path()
    test_sneaky_traversal_path()
    print("All tests passed.")
