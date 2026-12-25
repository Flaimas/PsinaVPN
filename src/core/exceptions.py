class AppError(Exception):
    """Базовое исключение для всех ошибок сервиса"""

    default_message: str = "Ошибка приложения!"

    def __init__(self, message: str | None = None) -> None:
        self.message = message or self.default_message
        super().__init__(self.message)
