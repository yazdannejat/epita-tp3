
"""Payment orchestration and external notification service layer."""

import os
import requests

from campuspay.exceptions import (
    InsufficientFundsError,
    MissingApiKeyError,
    NotificationFailedError,
)
from campuspay.repository import WalletRepository
from campuspay.wallet import calculate_discount


class PaymentService:
    """Service orchestrating payments, discount application, and third-party notifications."""

    DEFAULT_NOTIFICATION_URL = (
        "https://api.campuspay-notifications.internal/v1/notify"
    )

    def __init__(
        self,
        repo: WalletRepository,
        notification_url: str = DEFAULT_NOTIFICATION_URL
    ) -> None:
        self.repo = repo
        self.notification_url = notification_url

    def send_payment_notification(
        self,
        student_id: str,
        amount_cents: int,
        message: str
    ) -> bool:
        """Sends an outbound notification via external HTTP API."""

        # 1. Read API key
        api_key = os.getenv("CAMPUSPAY_API_KEY")

        if not api_key:
            raise MissingApiKeyError(
                "CAMPUSPAY_API_KEY not configured"
            )

        # 2. Prepare request
        headers = {
            "Authorization": f"Bearer {api_key}"
        }

        payload = {
            "student_id": student_id,
            "amount_cents": amount_cents,
            "message": message
        }

        # 3. Send HTTP POST request
        try:
            response = requests.post(
                self.notification_url,
                headers=headers,
                json=payload,
                timeout=5.0
            )

        except requests.exceptions.RequestException as err:
            raise NotificationFailedError(
                "Failed to reach notification gateway"
            ) from err

        # 4. Check HTTP response
        if response.status_code != 200:
            raise NotificationFailedError(
                f"HTTP error: {response.status_code}"
            )

        # 5. Successful notification
        return True

    def pay_with_discount(
        self,
        student_id: str,
        amount_cents: int,
        item_name: str
    ) -> int:
        """Applies student discount, deducts balance, and triggers notification."""

        # 1. Retrieve student wallet
        wallet = self.repo.get_wallet(student_id)

        # 2. Calculate discount
        discount = calculate_discount(
            amount_cents,
            wallet.profile
        )

        # 3. Calculate final price
        final_price = amount_cents - discount

        # 4. Check sufficient funds BEFORE modifying balance
        if wallet.balance_cents < final_price:
            raise InsufficientFundsError(
                f"Insufficient funds for purchase: {student_id}"
            )

        # 5. Deduct payment
        wallet.balance_cents -= final_price

        # 6. Send notification
        self.send_payment_notification(
            student_id=student_id,
            amount_cents=final_price,
            message=f"Payment for {item_name}"
        )

        # 7. Return final charged amount
        return final_price
