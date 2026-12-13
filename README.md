# Code2APK (Android + Windows)

Выбираешь папку или ZIP -> файлы вытаскиваются -> «Просто залить» в GitHub или «Собрать APK».

## Как получить приложения
1. Создай пустой репозиторий на GitHub и залей туда содержимое этого архива (в корне должны лежать `app/`, `desktop/`, `shared/`, `.github/`).
2. Открой вкладку **Actions** -> **Build Code2APK (APK + EXE)** (запускается сам при пуше).
3. Через несколько минут готовые файлы появятся в **Releases** (`Code2APK.apk`, `Code2APK.exe`) и в Artifacts.

## Токен GitHub
Classic token с правами `repo` + `workflow`. Вводится только в настройках приложения:
Android — хранится в Android Keystore, Windows — шифруется DPAPI. В репозиторий не попадает.

## Структура
- `app/` — Android (Kotlin, Compose)
- `desktop/code2apk.py` — Windows-версия (Python/tkinter -> exe через PyInstaller)
- `shared/builder/` — общий сборщик APK (workflow + шаблон WebView), используется обеими версиями
