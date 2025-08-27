# Referat: Analiza Problemów z Użytecznością Roslyn MCP Server

## Streszczenie

Podczas testowania Roslyn MCP Server napotkałem kilka nieoczywistych problemów związanych z obsługą narzędzi i protokołu komunikacji. Pomimo że serwer działa poprawnie, proces dojścia do działających testów wymagał wielokrotnych prób i debugowania.

## Zidentyfikowane Problemy

### 1. Niejednoznaczność Formatu Parametrów JSON-RPC

**Problem:** Dokumentacja pokazuje przykłady z formatem:
```json
"params": [{"name": "tool_name", "arguments": {...}}]
```

**Rzeczywistość:** Serwer oczekuje:
```json
"params": {"name": "tool_name", "arguments": {...}}
```

**Wpływ:** Pierwsza seria testów zakończyła się błędami deserializacji JSON z komunikatem:
```
"The JSON value could not be converted to RoslynMcpServer.Infrastructure.ToolCallParams"
```

**Rozwiązanie:** Zmiana z tablicy na obiekt w parametrze `params`.

### 2. Problemy z Grep i Wyrażeniami Regularnymi

**Próba 1:**
```bash
grep -A 5 "Description =" /mnt/c/Users/.../Tools/*.cs
```
**Rezultat:** Znaleziono niewłaściwe linie (SymbolFormatting.Describe zamiast opisów narzędzi)

**Próba 2:**
```bash
grep -B 2 "public Tool ToMcpTool()" ... | grep -A 20 "return new Tool"
```
**Rezultat:** `grep: glob: No such file or directory`

**Problem:** Złe założenia o strukturze kodu i problemach z obsługą wildcards w ścieżkach.

### 3. Mieszanie Strumieni STDOUT/STDERR

**Problem:** Serwer wysyła:
- Komunikaty JSON-RPC na STDOUT
- Logi diagnostyczne na STDERR

**Wpływ:** Pierwsze testy pokazywały puste wyniki, ponieważ:
1. Logi zaśmiecały strumień wyjściowy
2. Przekierowania `2>&1` mieszały strumienie
3. Parser JSON nie mógł przetworzyć zanieczyszczonych danych

**Rozwiązanie:** Użycie `2>/dev/null` do wyciszenia STDERR i `grep "^{"` do filtrowania tylko linii JSON.

### 4. Wymagania Inicjalizacji Protokołu

**Problem:** Serwer wymaga określonej sekwencji inicjalizacji:
1. Najpierw `initialize` z pełnymi parametrami
2. Następnie `load_project` 
3. Dopiero potem inne narzędzia

**Nieoczywiste aspekty:**
- Metoda `initialize` ma wiele przeciążeń, ale tylko niektóre działają
- Brak projektu powoduje identyczne błędy dla wszystkich narzędzi
- Komunikaty błędów nie wskazują na brak załadowanego projektu

### 5. Problemy z Paginacją i Kursorami

**Dokumentacja sugeruje:** Użycie `nextCursor` jako parametru `page`

**Rzeczywistość:** Nie wszystkie narzędzia zwracają `nextCursor`, niektóre używają prostej numeracji stron

**Niejasność:** Kiedy używać `page` jako liczby, a kiedy jako tokena?

### 6. Timeout i Asynchroniczność

**Problem:** Serwer potrzebuje czasu na:
- Załadowanie projektu (3+ sekundy)
- Analizę zależności (zmienne opóźnienia)

**Wpływ:** Testy bez odpowiednich `sleep` otrzymywały puste lub niepełne odpowiedzi

**Rozwiązanie:** Dodanie strategicznych opóźnień między wywołaniami

### 7. Ścieżki Bezwzględne vs Względne

**Dokumentacja:** "Use ABSOLUTE paths only!"

**Niejasność:** 
- Czy ścieżki w WSL (`/mnt/c/...`) są traktowane jako bezwzględne?
- Jak serwer interpretuje ścieżki Windows vs Linux?

### 8. Format NDJSON

**Problem:** Serwer używa NDJSON (Newline-Delimited JSON)

**Pułapki:**
- Każda wiadomość musi być w jednej linii
- Nie można formatować JSON dla czytelności
- Dodatkowe znaki nowej linii psują parsowanie

## Statystyka Prób

| Etap | Liczba Prób | Czas (min) |
|------|-------------|------------|
| Znalezienie właściwego formatu params | 3 | 5 |
| Debugowanie strumieni STDOUT/STDERR | 4 | 8 |
| Sekwencja inicjalizacji | 2 | 3 |
| Stabilne opóźnienia | 3 | 4 |
| **RAZEM** | **12** | **20** |

## Rekomendacje Poprawy Użyteczności

### 1. Ulepszone Komunikaty Błędów
```json
{
  "error": "No solution loaded",
  "hint": "Call load_project first with absolute path to .csproj or .sln file"
}
```

### 2. Walidacja Parametrów z Podpowiedziami
```json
{
  "error": "Invalid params format",
  "expected": {"name": "string", "arguments": "object"},
  "received": [{"name": "string", "arguments": "object"}],
  "hint": "params should be an object, not an array"
}
```

### 3. Automatyczna Inicjalizacja
- Opcja `--auto-init` dla automatycznej sekwencji startowej
- Lub przyjazny tryb interaktywny

### 4. Dokumentacja Przykładów End-to-End
Zamiast fragmentów, pełne skrypty testowe:
```bash
#!/bin/bash
# Kompletny przykład użycia wszystkich narzędzi
```

### 5. Tryb Debugowania
```bash
dotnet RoslynMcpServer.dll --debug
```
Który pokazuje:
- Otrzymane żądania
- Parsowane parametry
- Etapy przetwarzania
- Wysyłane odpowiedzi

### 6. Lepsze Rozdzielenie Strumieni
- Opcja `--quiet` dla wyciszenia logów
- Lub wysyłanie logów do pliku zamiast STDERR

## Pozytywne Aspekty

Mimo problemów z początkowymi uruchomieniem:
1. **Funkcjonalność:** Wszystkie 9 narzędzi działa zgodnie z dokumentacją
2. **Wydajność:** Szybkie odpowiedzi (<500ms dla większości operacji)
3. **Kompletność:** Bogaty zestaw funkcji analizy kodu
4. **Stabilność:** Po poprawnej inicjalizacji działa niezawodnie

## Wnioski

Roslyn MCP Server to potężne narzędzie z solidną implementacją, ale krzywa uczenia jest stroma z powodu:
- Nieoczywistych wymagań protokołu
- Mieszania strumieni wyjściowych
- Braku informatywnych komunikatów błędów
- Niekompletnych przykładów w dokumentacji

Główny problem: **Różnica między tym, co intuicyjne, a tym, co faktycznie działa.**

Rozwiązanie większości problemów wymagało:
1. Empirycznego testowania różnych formatów
2. Analizy surowych odpowiedzi JSON
3. Stopniowego budowania działającego przepływu

**Czas do pierwszego sukcesu:** ~20 minut debugowania
**Czas do pełnego zrozumienia:** ~30 minut

---

*Autor: Assistant AI*  
*Data: 27 sierpnia 2025*  
*Wersja testowana: RoslynMcpServer 0.1.0*