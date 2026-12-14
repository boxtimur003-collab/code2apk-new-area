package com.code2apk

import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.TextUnit

private val RU = mapOf(
    "Your Code. Android App." to "Ваш код. Android-приложение.",
    "Upload Your Project" to "Загрузите проект",
    "Select a folder or ZIP archive\nwith your code" to "Выберите папку или ZIP-архив\nс вашим кодом",
    "Continue" to "Продолжить",
    "Select Folder or ZIP" to "Выбрать папку или ZIP",
    "First add your GitHub login and token in Settings (gear icon)." to "Сначала добавьте логин и токен GitHub в настройках (шестерёнка).",
    "How it works:" to "Как это работает:",
    "1. Choose a folder or ZIP with your project" to "1. Выберите папку или ZIP с проектом",
    "2. Choose: just upload, or build an APK" to "2. Решите: просто загрузить или собрать APK",
    "3. Choose or create a repository" to "3. Выберите или создайте репозиторий",
    "4. Get the result" to "4. Получите результат",
    "Supported:" to "Поддерживается:",
    "Select Project Type" to "Откуда взять проект",
    "From Files" to "Из папки",
    "Select a folder" to "Выбрать папку",
    "From ZIP Archive" to "Из ZIP-архива",
    "Select a ZIP file" to "Выбрать ZIP-файл",
    "Project ready" to "Проект готов",
    "What do you want to do?" to "Что сделать дальше?",
    "Review files" to "Проверить файлы",
    "Just upload" to "Просто загрузить",
    "Push the files to a GitHub repository" to "Отправить файлы в репозиторий GitHub",
    "Build APK" to "Собрать APK",
    "Upload and get an Android app" to "Загрузить и получить Android-приложение",
    "Upload to GitHub" to "Загрузка на GitHub",
    "Repository link (ends with .git)" to "Ссылка на репозиторий (оканчивается на .git)",
    "My repositories" to "Мои репозитории",
    "New repository" to "Новый репозиторий",
    "Commit message (empty = default)" to "Название коммита (пусто = по умолчанию)",
    "Replace repo contents (removes other files)" to "Заменить содержимое (удалит остальные файлы)",
    "Upload" to "Загрузить",
    "Search" to "Поиск",
    "Name" to "Название",
    "Description (optional)" to "Описание (необязательно)",
    "Private" to "Приватный",
    "Create" to "Создать",
    "Empty repository" to "Пустой репозиторий",
    "Repository not found" to "Репозиторий не найден",
    "New empty repository" to "Новый пустой репозиторий",
    "App Name" to "Название приложения",
    "Version" to "Версия",
    "Package (empty = auto)" to "Package (пусто = авто)",
    "App Icon" to "Иконка приложения",
    "Change Icon" to "Выбрать иконку",
    "Enable Splash Screen" to "Заставка при запуске",
    "Enable Full Screen" to "Полный экран",
    "Settings" to "Настройки",
    "Login" to "Логин",
    "Token" to "Токен",
    "Token (saved - leave empty to keep)" to "Токен (сохранён — пусто = оставить)",
    "The token is stored encrypted on this device (Android Keystore) and is only sent to GitHub. Needs repo + workflow permissions." to "Токен хранится зашифрованно на устройстве (Android Keystore) и отправляется только в GitHub. Нужны права repo + workflow.",
    "Save Settings" to "Сохранить",
    "Remove token" to "Удалить токен",
    "Black theme" to "Чёрная тема",
    "Files" to "Файлы",
    "Select all" to "Выбрать все",
    "Select none" to "Снять все",
    "Done" to "Готово",
    "Uploading" to "Загрузка",
    "Building APK" to "Сборка APK",
    "Failed" to "Ошибка",
    "Working…" to "Выполняется…",
    "Parsing project files" to "Разбор файлов проекта",
    "Building resources" to "Сборка ресурсов",
    "Compiling APK" to "Компиляция APK",
    "Publishing" to "Публикация",
    "Keep the app open. This may take a few minutes…" to "Не закрывайте приложение — при закрытии всё останавливается. Это займёт несколько минут…",
    "Retry" to "Повторить",
    "Connecting to GitHub…" to "Подключение к GitHub…",
    "Creating commit…" to "Создание коммита…",
    "Starting build…" to "Запуск сборки…",
    "Generating APK…" to "Генерация APK…",
    "Downloading APK…" to "Скачивание APK…",
    "Uploaded!" to "Загружено!",
    "Your files are on GitHub." to "Ваши файлы уже на GitHub.",
    "Open on GitHub" to "Открыть на GitHub",
    "APK Ready!" to "APK готов!",
    "Your app has been successfully built." to "Приложение успешно собрано.",
    "Download APK" to "Скачать APK",
    "Build Another" to "Собрать ещё",
    "Project" to "Проект",
    "Action" to "Действие",
    "Details" to "Параметры",
    "Result" to "Результат",
    "Devices" to "Устройства",
    "Refresh" to "Обновить",
    "Other devices" to "Другие устройства",
    "Devices signed in to the same GitHub account. Files go through a private repository c2a-sync in your account." to "Устройства с одним аккаунтом GitHub. Файлы передаются через приватный репозиторий c2a-sync в вашем аккаунте.",
    "No other devices yet. Open Code2APK on another device with the same GitHub account." to "Других устройств пока нет. Откройте Code2APK на другом устройстве с тем же аккаунтом GitHub.",
    "Send file" to "Отправить файл",
    "Send project ZIP" to "Отправить проект ZIP",
    "Inbox" to "Входящие",
    "No incoming files" to "Входящих файлов нет",
    "just now" to "только что",
    "Add your GitHub token in Settings first" to "Сначала добавьте токен GitHub в настройках",
    "Repository link must look like https://github.com/USER/REPO.git" to "Ссылка должна быть вида https://github.com/ЛОГИН/РЕПО.git",
    "GitHub rejected the token (401). Check Settings." to "GitHub не принял токен (401). Проверьте настройки.",
    "Nothing to upload" to "Нечего загружать",
    "Enter your GitHub token" to "Введите токен GitHub",
    "Repository created" to "Репозиторий создан",
    "Token removed" to "Токен удалён",
    "File is larger than 20 MB" to "Файл больше 20 МБ",
    "Package must look like com.name.app" to "Package должен быть вида com.name.app"
)

private val RULES = listOf(
    Regex("(\\d+) of (\\d+) files will be uploaded") to "Будет загружено $1 из $2 файлов",
    Regex("Last commit: (.*) · (.*)") to "Последний коммит: $1 · $2",
    Regex("Uploading files… (\\d+)/(\\d+)") to "Загрузка файлов… $1/$2",
    Regex("This device: (.*)") to "Это устройство: $1",
    Regex("Sent to (.*)") to "Отправлено: $1",
    Regex("Saved: Downloads/(.*)") to "Сохранено: Загрузки/$1",
    Regex("Connected as (.*)") to "Подключено: $1",
    Regex("Token belongs to (.*)") to "Токен принадлежит $1",
    Regex("from (.*) · (.*) KB") to "от $1 · $2 КБ",
    Regex("(\\d+) min ago") to "$1 мин назад",
    Regex("(\\d+) h ago") to "$1 ч назад",
    Regex("(\\d+) d ago") to "$1 дн назад",
    Regex("Repository (.*) not found\\. Create it on GitHub first\\.") to "Репозиторий $1 не найден. Сначала создайте его на GitHub.",
    Regex("Sensitive file in project: (.*)\\. Remove it and try again\\.") to "Секретный файл в проекте: $1. Исключите его и повторите.",
    Regex("A token/secret key was found in (.*)\\. Upload stopped\\.") to "В файле $1 найден токен или секретный ключ. Загрузка остановлена.",
    Regex("Build failed\\. Logs: (.*)") to "Сборка не удалась. Логи: $1",
    Regex("File is larger than 20 MB: (.*)") to "Файл больше 20 МБ: $1",
    Regex("Cannot start the build \\((\\d+)\\)\\..*") to "Не удалось запустить сборку ($1). Включите Actions в репозитории и дайте токену право workflow."
)

fun tr(s: String): String {
    if (!Th.ru) return s
    RU[s]?.let { return it }
    for ((re, rep) in RULES) {
        val m = re.matchEntire(s) ?: continue
        var out = rep
        for (i in m.groupValues.indices.reversed()) out = out.replace("$" + i, m.groupValues[i])
        return out
    }
    return s
}

// Text с автопереводом (русский / английский переключается в настройках)
@Composable
fun Tx(
    text: String, modifier: Modifier = Modifier, color: Color = Color.Unspecified, fontSize: TextUnit = TextUnit.Unspecified,
    fontWeight: FontWeight? = null, textAlign: TextAlign? = null
) {
    androidx.compose.material3.Text(tr(text), modifier = modifier, color = color, fontSize = fontSize, fontWeight = fontWeight, textAlign = textAlign)
}
