import io
import sys
import unittest
from pathlib import Path

from PIL import Image
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
import main as appmod


class AdminFeatureTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.engine = create_engine(
            "sqlite://",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        cls.local_session = sessionmaker(bind=cls.engine, autoflush=False, autocommit=False)

        def override_db():
            db = cls.local_session()
            try:
                yield db
            finally:
                db.close()

        appmod.app.dependency_overrides[appmod.db_session] = override_db
        appmod.app.dependency_overrides[appmod.admin_required] = lambda: appmod.Admin(
            id=1, email="test@example.com"
        )
        appmod._db_ready = True

    @classmethod
    def tearDownClass(cls):
        appmod.app.dependency_overrides.clear()
        cls.engine.dispose()

    def setUp(self):
        appmod.Base.metadata.drop_all(self.engine)
        appmod.Base.metadata.create_all(self.engine)
        self.client = TestClient(appmod.app)

    def tearDown(self):
        self.client.close()

    def test_uploaded_image_is_compressed_served_and_cleaned(self):
        original = io.BytesIO()
        Image.new("RGB", (1800, 1200), (180, 70, 40)).save(original, format="JPEG", quality=95)
        upload = self.client.post(
            "/api/v1/admin/images",
            files={"file": ("menu.jpg", original.getvalue(), "image/jpeg")},
        )

        self.assertEqual(upload.status_code, 200, upload.text)
        uploaded = upload.json()
        self.assertLessEqual(uploaded["size_bytes"], appmod.MAX_MENU_IMAGE_STORED_BYTES)
        self.assertEqual(self.client.get(uploaded["image_url"]).headers["content-type"], "image/webp")
        invalid = self.client.post(
            "/api/v1/admin/images",
            files={"file": ("not-image.jpg", b"invalid image data", "image/jpeg")},
        )
        self.assertEqual(invalid.status_code, 422)

        menu = self.client.post(
            "/api/v1/admin/menus",
            json={
                "name": "Menu Test",
                "category": "Mie",
                "price": 15000,
                "image_url": uploaded["image_url"],
            },
        )
        self.assertEqual(menu.status_code, 200, menu.text)
        self.assertEqual(self.client.delete(f"/api/v1/admin/images/{uploaded['id']}").status_code, 409)

        updated = self.client.put(
            f"/api/v1/admin/menus/{menu.json()['id']}",
            json={
                "name": "Menu Test",
                "category": "Mie",
                "price": 15000,
                "image_url": "",
            },
        )
        self.assertEqual(updated.status_code, 200, updated.text)
        self.assertEqual(self.client.get(uploaded["image_url"]).status_code, 404)

    def test_attendance_rejects_duplicate_check_in_and_check_out(self):
        employee = self.client.post("/api/v1/admin/attendance/employees", json={"name": "Sari"})
        self.assertEqual(employee.status_code, 200, employee.text)
        self.assertEqual(
            self.client.post("/api/v1/admin/attendance/employees", json={"name": "sari"}).status_code,
            409,
        )
        employee_id = employee.json()["id"]
        path = f"/api/v1/admin/attendance/employees/{employee_id}"

        self.assertEqual(self.client.post(f"{path}/check-out").status_code, 409)
        self.assertEqual(self.client.post(f"{path}/check-in").status_code, 200)
        self.assertEqual(self.client.post(f"{path}/check-in").status_code, 409)
        daily = self.client.get(
            "/api/v1/admin/attendance",
            params={"day": appmod.today_wib().isoformat()},
        )
        self.assertIsNotNone(daily.json()["employees"][0]["check_in_at"])
        self.assertIsNone(daily.json()["employees"][0]["check_out_at"])

        self.assertEqual(self.client.post(f"{path}/check-out").status_code, 200)
        self.assertEqual(self.client.post(f"{path}/check-out").status_code, 409)


if __name__ == "__main__":
    unittest.main()
