import os, tempfile, uuid, base64, io, json, unittest
from unittest.mock import patch
from PIL import Image
from fastapi.testclient import TestClient

os.environ.setdefault("DATABASE_URL", "sqlite:///" + tempfile.mktemp(suffix=".db"))
from mobile import certificate
from main import app
from db import engine
import vision


class Phone(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        env = patch.dict(os.environ, {"PAIR_PATH": self.tmp.name})
        env.start()
        self.addCleanup(env.stop)
        certificate()
        self.c = TestClient(app).__enter__()
        self.addCleanup(self.c.__exit__, None, None, None)
        self.creds = {
            "email": uuid.uuid4().hex + "@example.org",
            "password": "demo-password",
        }
        self.c.post("/api/auth/register", json=self.creds).raise_for_status()
        self.c.put("/api/kitchen", json={"equipment": ["stove"]}).raise_for_status()
        data = self.c.post("/api/pair", json={"host": "192.168.1.12"}).json()
        self.assertTrue(base64.b64decode(data["png"]).startswith(b"\x89PNG"))
        self.link = dict(self.creds, code=data["code"].split("|")[-1])
        self.phone = TestClient(app)
        self.assertEqual(
            self.phone.post(
                "/api/link", json=dict(self.link, password="wrongabc")
            ).status_code,
            401,
        )
        self.phone.headers["Authorization"] = (
            "Bearer " + self.phone.post("/api/link", json=self.link).json()["token"]
        )

    def test_pair(self):
        self.assertEqual(self.phone.post("/api/link", json=self.link).status_code, 401)
        self.assertTrue(self.c.get("/api/state").json()["linked"])
        self.assertEqual(
            self.c.post("/api/pair", json={"host": "192.168.1.12"}).status_code, 400
        )
        with patch.dict(os.environ, {"MOBILE_ONLY": "1"}):
            self.assertEqual(self.c.get("/api/state").status_code, 403)
            self.assertEqual(self.phone.post("/api/unpair", json={}).status_code, 403)
            self.phone.get("/api/state").raise_for_status()
        self.c.post("/api/unpair", json={}).raise_for_status()
        self.assertEqual(self.phone.get("/api/state").status_code, 401)

    def test_vision(self):
        out = io.BytesIO()
        Image.new("RGB", (48, 48)).save(out, "JPEG")
        payload = {"image": base64.b64encode(out.getvalue()).decode()}
        items = ["Яйца", "Молоко", "Молоко", "Неизвестно"]
        with patch("vision.urllib.request.urlopen") as mock:
            mock.return_value.__enter__.return_value = io.BytesIO(
                json.dumps(
                    dict(message=dict(content=json.dumps(dict(eggs=4, items=items))))
                ).encode()
            )
            result = self.phone.post("/api/scan", json=payload)
            result.raise_for_status()
            self.assertEqual([x["qty"] for x in result.json()], [4, 750])
        self.assertEqual(self.c.get("/api/state").json()["inventory"], [])
        body = {"before": [], "added": result.json()}
        self.phone.post("/api/accept", json=body).raise_for_status()
        self.assertEqual(len(self.c.get("/api/state").json()["inventory"]), 2)
        self.assertEqual(self.phone.post("/api/accept", json=body).status_code, 409)
        self.assertEqual(
            self.phone.post("/api/scan", json={"image": "bad"}).status_code, 400
        )
        self.phone.post("/api/logout", json={}).raise_for_status()
        self.assertFalse(self.c.get("/api/state").json()["linked"])
