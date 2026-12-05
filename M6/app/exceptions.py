from fastapi import status


class AppException(Exception):
    """Bazowy wyjątek aplikacyjny gwarantujący spójny format błędu JSON."""

    def __init__(self, status_code: int, code: str, message: str) -> None:
        self.status_code = status_code
        self.code = code
        self.message = message
        super().__init__(message)


def attendance_not_found_error() -> AppException:
    return AppException(
        status_code=status.HTTP_404_NOT_FOUND,
        code="ATTENDANCE_NOT_FOUND",
        message="Nie znaleziono rekordu obecności",
    )


def event_not_found_error() -> AppException:
    return AppException(
        status_code=status.HTTP_404_NOT_FOUND,
        code="EVENT_NOT_FOUND",
        message="Wybrane wydarzenie nie istnieje",
    )


def participant_not_registered_error() -> AppException:
    return AppException(
        status_code=status.HTTP_409_CONFLICT,
        code="PARTICIPANT_NOT_REGISTERED",
        message="Użytkownik nie znajduje się na głównej liście zapisanych na to wydarzenie",
    )


def external_service_error(service_name: str) -> AppException:
    return AppException(
        status_code=status.HTTP_502_BAD_GATEWAY,
        code="EXTERNAL_SERVICE_UNAVAILABLE",
        message=f"Błąd komunikacji z zewnętrznym modułem: {service_name}",
    )


def unauthorized_error(
    message: str = "Brak ważnego tokenu uwierzytelniającego",
) -> AppException:
    return AppException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        code="UNAUTHORIZED",
        message=message,
    )


def forbidden_error(
    message: str = "Brak uprawnień do wykonania tej operacji",
) -> AppException:
    return AppException(
        status_code=status.HTTP_403_FORBIDDEN,
        code="FORBIDDEN",
        message=message,
    )