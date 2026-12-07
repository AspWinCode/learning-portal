from datetime import datetime

from app.schemas.sales import LeadResponse


def test_lead_response_accepts_reserved_placeholder_email() -> None:
    response = LeadResponse.model_validate(
        {
            "id": 1,
            "owner_id": 1,
            "contact_name": "Тест",
            "phone": "+70000000000",
            "email": "tirskix-roblox-0712@example.invalid",
            "status": "new",
            "created_at": datetime(2026, 12, 7),
        }
    )

    assert response.email == "tirskix-roblox-0712@example.invalid"
