from routers.securities import SecurityResponse


def test_security_response_includes_rate_type():
    assert "rate_type" in SecurityResponse.model_fields
