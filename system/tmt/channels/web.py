from .base import Channel


class Web(Channel):
    name = "web"
    label = "Website tmt-craft.com"
    caps = {"orders", "inbox"}
    note = "Đơn và liên hệ gửi từ website vào thẳng hệ thống. Trả lời khách web qua điện thoại/Zalo/email."

    def check(self) -> dict:
        return {"ok": True}
