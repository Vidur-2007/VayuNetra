from vayunetra_intel.ai.pii import mask_any, mask_pii


def test_masks_indian_phone_formats():
    for s in ("9848022338", "98480 22338", "98480-22338", "+91 98480 22338", "+91-9848022338", "040-23456789"):
        assert "[PHONE]" in mask_pii(f"call {s} now"), s
        assert not any(ch.isdigit() for ch in mask_pii(s)), s


def test_masks_email_aadhaar_pan_plate():
    out = mask_pii("ravi.k+air@example.co.in 1234 5678 9012 ABCDE1234F TS 09 EA 1234")
    assert out == "[EMAIL] [AADHAAR] [PAN] [PLATE]"


def test_keeps_air_quality_numbers():
    s = "PM2.5 224.0 µg/m³ at 22:00, NAQI 359, ratio 0.78, 2025-10-20T16:30:00Z"
    assert mask_pii(s) == s


def test_mask_any_recurses():
    assert mask_any({"a": ["x 9848022338"], "b": 3}) == {"a": ["x [PHONE]"], "b": 3}
