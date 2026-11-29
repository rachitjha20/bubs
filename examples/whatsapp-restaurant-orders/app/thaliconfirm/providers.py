"""Provider interfaces. v1 ships fakes; real adapters (Meta Cloud API, an Indian IVR
provider on a DLT-registered service-call number) implement the same two methods."""


class WhatsAppClient:
    def send_text(self, phone_number_id, to, body):
        raise NotImplementedError

    def send_buttons(self, phone_number_id, to, body, buttons):
        """buttons: list of (id, title); max 3 per Meta's reply-button limit."""
        raise NotImplementedError


class VoiceClient:
    def place_confirmation_call(self, to, order_id, script):
        """Start an IVR call; the provider later POSTs the keypress to /webhooks/ivr.
        Returns the provider's call id."""
        raise NotImplementedError


class FakeWhatsApp(WhatsAppClient):
    def __init__(self):
        self.sent = []

    def send_text(self, phone_number_id, to, body):
        self.sent.append({"to": to, "body": body, "buttons": None})

    def send_buttons(self, phone_number_id, to, body, buttons):
        assert len(buttons) <= 3
        self.sent.append({"to": to, "body": body, "buttons": list(buttons)})


class FakeVoice(VoiceClient):
    def __init__(self):
        self.calls = []

    def place_confirmation_call(self, to, order_id, script):
        call_id = f"fake-call-{len(self.calls) + 1}"
        self.calls.append({"to": to, "order_id": order_id, "script": script, "id": call_id})
        return call_id
