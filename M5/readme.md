# EduEvent — Moduł 5: Kalendarz i harmonogram wydarzeń

Mikroserwis przygotowujący dane wydarzeń do widoku kalendarza i harmonogramu (widok dzienny, tygodniowy oraz miesięczny) oraz filtrujący wydarzenia według zakresu dat.

## Założenia architektoniczne
* **Brak własnej bazy danych:** moduł wyłącznie odczytuje wydarzenia z Modułu 2 (`IEventsAPI`) przez REST API (`/api/v1/events`, JSON).
* **Dostęp publiczny:** API kalendarza nie wymaga logowania ani tokenów (dostępne dla Uczestnika, Organizatora i Gościa). Widoczne są wydarzenia o statusach `PUBLISHED` oraz `CANCELLED`.
* **Architektura warstwowa:** `CalendarController` (endpointy REST i walidacja dat) -> `CalendarService` (wyliczanie zakresu, grupowanie po dniach w strefie `Europe/Warsaw`, sortowanie) -> `EventsApiClient` (komunikacja HTTP z Modułem 2 z obsługą paginacji).

## Struktura katalogu
```text
M5/
├── app/
│   ├── __init__.py
│   ├── main.py          # Punkt startowy FastAPI (CORS, router, obsługa błędów, pliki statyczne)
│   ├── controller.py    # ICalendarAPI, CalendarController, router /api/calendar oraz obsługa błędów
│   ├── service.py       # CalendarService (zakresy dat, grupowanie po dniach, puste dni, sortowanie)
│   ├── client.py        # EventsApiClient (pobieranie wydarzeń z Modułu 2 + opcjonalny tryb mocka)
│   ├── interfaces.py    # Kontrakt IEventsAPI
│   ├── models.py        # ViewType, Event, CalendarDay, CalendarView (serializacja JSON)
│   └── static/
│       ├── index.html   # Strona główna widoku kalendarza (serwowana pod /)
│       ├── style.css    # Arkusz stylów komponentu kalendarza (jasny/ciemny motyw, RWD)
│       └── calendar.js  # Komponent frontendowy (mountCalendar)
├── Dockerfile
├── docker-compose.yaml
├── requirements.txt
└── readme.md
```

## Uruchomienie (Docker)
Z poziomu katalogu `M5`:
```bash
docker compose up --build
```
Po uruchomieniu serwis jest dostępny pod adresem:
* `http://localhost:8005/` — interfejs webowy kalendarza,
* `http://localhost:8005/docs` — dokumentacja OpenAPI (Swagger UI).

### Zmienne środowiskowe
| Zmienna | Domyślnie w `docker-compose.yaml` | Opis |
|---|---|---|
| `EVENTS_API_URL` | `http://host.docker.internal:8002` | Adres bazowy API Modułu 2 |
| `USE_MOCK_EVENTS` | `false` | Gdy `true`, zwraca przykładowe wydarzenia bez łączenia z Modułem 2 |

## API
Wszystkie endpointy są typu `GET` i przyjmują wymagany parametr `date` w formacie `RRRR-MM-DD` (rok 1900–2100).

| Endpoint | Opis |
|---|---|
| `/api/calendar/day?date=2026-11-24` | Widok dzienny |
| `/api/calendar/week?date=2026-11-24` | Widok tygodniowy (poniedziałek–niedziela) |
| `/api/calendar/month?date=2026-11-24` | Widok miesięczny |
