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
        self.original_groq_api_key = appmod.settings.groq_api_key
        appmod.settings.groq_api_key = ""

    def tearDown(self):
        self.client.close()
        appmod.settings.groq_api_key = self.original_groq_api_key

    def create_menu(self):
        response = self.client.post(
            "/api/v1/admin/menus",
            json={
                "name": "Mie Uji",
                "category": "Mie",
                "price": 12000,
                "variants": [{"name": "Pedas", "additional_price": 2000}],
            },
        )
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()

    def create_order(self, menu_id, payment_method="cod", phone="081234567890"):
        return self.client.post(
            "/api/v1/orders",
            json={
                "customer": "Pelanggan Uji",
                "phone": phone,
                "address": "Jl. Contoh Nomor 10, Surabaya",
                "lat": -7.29,
                "lng": 112.80,
                "payment_method": payment_method,
                "items": [
                    {
                        "menu_id": menu_id,
                        "quantity": 2,
                        "variant": "Pedas",
                        "note": "Jangan terlalu pedas",
                    }
                ],
            },
        )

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

    def test_cod_checkout_tracking_and_order_status_flow(self):
        menu = self.create_menu()
        public_menu = self.client.get("/api/v1/menus")
        self.assertEqual(public_menu.status_code, 200, public_menu.text)
        self.assertEqual(public_menu.json()[0]["id"], menu["id"])

        checkout = self.create_order(menu["id"])
        self.assertEqual(checkout.status_code, 200, checkout.text)
        order = checkout.json()
        self.assertEqual(order["status"], "waiting_confirmation")
        self.assertIsNone(order["payment_url"])

        track = self.client.get(f"/api/v1/orders/track/{order['token']}")
        self.assertEqual(track.status_code, 200, track.text)
        self.assertEqual(track.json()["total"], 28000)
        self.assertEqual(track.json()["items"][0]["note"], "Jangan terlalu pedas")

        listed = self.client.get("/api/v1/admin/orders")
        self.assertEqual(listed.status_code, 200, listed.text)
        order_id = listed.json()["items"][0]["id"]
        invalid_step = self.client.patch(
            f"/api/v1/admin/orders/{order_id}/status",
            json={"status": "preparing"},
        )
        self.assertEqual(invalid_step.status_code, 409)

        for status in ("confirmed", "preparing"):
            updated = self.client.patch(
                f"/api/v1/admin/orders/{order_id}/status",
                json={"status": status},
            )
            self.assertEqual(updated.status_code, 200, updated.text)
            self.assertEqual(updated.json()["status"], status)

        location_before_delivery = self.client.patch(
            f"/api/v1/admin/orders/{order_id}/location",
            json={"lat": -7.29, "lng": 112.80, "accuracy_m": 15},
        )
        self.assertEqual(location_before_delivery.status_code, 409)
        on_delivery = self.client.patch(
            f"/api/v1/admin/orders/{order_id}/status",
            json={"status": "on_delivery"},
        )
        self.assertEqual(on_delivery.status_code, 200, on_delivery.text)
        location = self.client.patch(
            f"/api/v1/admin/orders/{order_id}/location",
            json={"lat": -7.30, "lng": 112.81, "accuracy_m": 15},
        )
        self.assertEqual(location.status_code, 200, location.text)
        self.assertEqual(location.json()["courier_location"]["lat"], -7.30)

        completed = self.client.patch(
            f"/api/v1/admin/orders/{order_id}/status",
            json={"status": "completed"},
        )
        self.assertEqual(completed.status_code, 200, completed.text)
        self.assertEqual(completed.json()["status"], "completed")
        self.assertEqual(
            self.client.get(f"/api/v1/orders/track/{order['token']}").json()["status"],
            "completed",
        )
        invalid_phone = self.create_order(menu["id"], phone="123")
        self.assertEqual(invalid_phone.status_code, 422)

    def test_review_is_available_after_completion_only(self):
        menu = self.create_menu()
        order = self.create_order(menu["id"]).json()
        early_review = self.client.post(
            f"/api/v1/reviews/{order['token']}",
            json={"text": "Mie ini enak sekali dan pelayanannya ramah."},
        )
        self.assertEqual(early_review.status_code, 409)

        listed = self.client.get("/api/v1/admin/orders")
        order_id = listed.json()["items"][0]["id"]
        for status in ("confirmed", "preparing", "on_delivery", "completed"):
            updated = self.client.patch(
                f"/api/v1/admin/orders/{order_id}/status",
                json={"status": status},
            )
            self.assertEqual(updated.status_code, 200, updated.text)

        review_text = "Mie ini enak sekali dan pelayanannya ramah."
        submitted = self.client.post(
            f"/api/v1/reviews/{order['token']}",
            json={"text": review_text},
        )
        self.assertEqual(submitted.status_code, 200, submitted.text)
        duplicate = self.client.post(
            f"/api/v1/reviews/{order['token']}",
            json={"text": review_text},
        )
        self.assertEqual(duplicate.status_code, 409)

    def test_chatbot_returns_local_fallback_without_api_key(self):
        response = self.client.post(
            "/api/v1/chat",
            json={"message": "Apakah Mie Uji tersedia?", "history": []},
        )
        self.assertEqual(response.status_code, 200, response.text)
        self.assertIn("Asisten belum aktif", response.json()["reply"])

    def test_qris_proof_requires_admin_verification_and_supports_retry(self):
        menu = self.create_menu()
        checkout = self.create_order(menu["id"], payment_method="qris")
        self.assertEqual(checkout.status_code, 200, checkout.text)
        order = checkout.json()
        self.assertEqual(order["status"], "awaiting_payment")
        self.assertIn("/bayar/", order["payment_url"])
        self.assertEqual(
            self.client.get(f"/api/v1/orders/track/{order['token']}").json()["payment_status"],
            "pending",
        )

        listed = self.client.get("/api/v1/admin/orders")
        order_id = listed.json()["items"][0]["id"]
        blocked = self.client.patch(
            f"/api/v1/admin/orders/{order_id}/status",
            json={"status": "confirmed"},
        )
        self.assertEqual(blocked.status_code, 409)

        fake_file = self.client.post(
            f"/api/v1/payments/qris/proof/{order['token']}",
            files={"file": ("proof.png", b"not an image", "image/png")},
        )
        self.assertEqual(fake_file.status_code, 422)
        oversized = self.client.post(
            f"/api/v1/payments/qris/proof/{order['token']}",
            files={"file": ("proof.png", b"x" * (appmod.MAX_PAYMENT_PROOF_UPLOAD_BYTES + 1), "image/png")},
        )
        self.assertEqual(oversized.status_code, 413)

        image = io.BytesIO()
        Image.new("RGB", (240, 160), (10, 90, 40)).save(image, format="PNG")
        proof_upload = self.client.post(
            f"/api/v1/payments/qris/proof/{order['token']}",
            files={"file": ("proof.png", image.getvalue(), "image/png")},
        )
        self.assertEqual(proof_upload.status_code, 200, proof_upload.text)
        tracked = self.client.get(f"/api/v1/orders/track/{order['token']}")
        self.assertEqual(tracked.json()["payment_status"], "under_review")
        self.assertNotIn("id", tracked.json()["payment_proof"])
        proof_id = self.client.get("/api/v1/admin/orders").json()["items"][0]["payment_proof"]["id"]
        self.assertEqual(
            self.client.post(
                f"/api/v1/payments/qris/proof/{order['token']}",
                files={"file": ("proof.png", image.getvalue(), "image/png")},
            ).status_code,
            409,
        )

        image_response = self.client.get(f"/api/v1/admin/payment-proofs/{proof_id}/image")
        self.assertEqual(image_response.status_code, 200)
        self.assertEqual(image_response.headers["content-type"], "image/png")
        self.assertEqual(image_response.content, image.getvalue())
        admin_override = appmod.app.dependency_overrides.pop(appmod.admin_required)
        try:
            unauthorized = self.client.get(f"/api/v1/admin/payment-proofs/{proof_id}/image")
            self.assertEqual(unauthorized.status_code, 401)
        finally:
            appmod.app.dependency_overrides[appmod.admin_required] = admin_override

        missing_reason = self.client.patch(
            f"/api/v1/admin/payment-proofs/{proof_id}",
            json={"decision": "reject"},
        )
        self.assertEqual(missing_reason.status_code, 422)
        rejection = self.client.patch(
            f"/api/v1/admin/payment-proofs/{proof_id}",
            json={"decision": "reject", "rejection_reason": "Nominal belum sesuai."},
        )
        self.assertEqual(rejection.status_code, 200, rejection.text)
        tracked = self.client.get(f"/api/v1/orders/track/{order['token']}")
        self.assertEqual(tracked.json()["payment_status"], "rejected")
        self.assertEqual(
            tracked.json()["payment_proof"]["rejection_reason"],
            "Nominal belum sesuai.",
        )

        retry = self.client.post(
            f"/api/v1/payments/qris/proof/{order['token']}",
            files={"file": ("proof.png", image.getvalue(), "image/png")},
        )
        self.assertEqual(retry.status_code, 200, retry.text)
        retry_proof_id = self.client.get("/api/v1/admin/orders").json()["items"][0]["payment_proof"]["id"]
        approval = self.client.patch(
            f"/api/v1/admin/payment-proofs/{retry_proof_id}",
            json={"decision": "approve"},
        )
        self.assertEqual(approval.status_code, 200, approval.text)
        tracked = self.client.get(f"/api/v1/orders/track/{order['token']}")
        self.assertEqual(tracked.json()["payment_status"], "paid")
        self.assertEqual(tracked.json()["status"], "waiting_confirmation")
        self.assertEqual(
            self.client.post(f"/api/v1/payments/mock/confirm/{order['token']}").status_code,
            404,
        )

    def test_store_whatsapp_number_normalization_and_validation(self):
        saved = self.client.put(
            "/api/v1/admin/settings/store",
            json={"whatsapp_number": "081234567890"},
        )
        self.assertEqual(saved.status_code, 200, saved.text)
        self.assertEqual(saved.json()["whatsapp_number"], "6281234567890")
        self.assertEqual(
            self.client.get("/api/v1/admin/settings").json()["whatsapp_number"],
            "6281234567890",
        )

        invalid = self.client.put(
            "/api/v1/admin/settings/store",
            json={"whatsapp_number": "nomor-tidak-valid"},
        )
        self.assertEqual(invalid.status_code, 422)


if __name__ == "__main__":
    unittest.main()
