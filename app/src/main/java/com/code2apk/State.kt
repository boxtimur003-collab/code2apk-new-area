package com.code2apk

import android.content.ContentValues
import android.content.Context
import android.content.Intent
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.graphics.ImageDecoder
import android.net.Uri
import android.os.Environment
import android.os.Handler
import android.os.Looper
import android.provider.MediaStore
import android.provider.OpenableColumns
import android.util.Base64
import android.widget.Toast
import androidx.compose.runtime.*
import androidx.core.content.FileProvider
import androidx.documentfile.provider.DocumentFile
import kotlinx.coroutines.*
import org.json.JSONArray
import org.json.JSONObject
import java.io.ByteArrayOutputStream
import java.io.File
import java.io.IOException
import java.net.HttpURLConnection
import java.net.URL
import java.nio.ByteBuffer
import java.nio.charset.CharacterCodingException
import java.nio.charset.CodingErrorAction
import java.util.zip.ZipEntry
import java.util.zip.ZipInputStream
import java.util.zip.ZipOutputStream

val SKIP_DIRS = setOf(".git", "node_modules", ".gradle", "__MACOSX")
fun junk(n: String) = n == ".DS_Store" || n == "Thumbs.db" || n == "desktop.ini" || n.endsWith("~") || n.endsWith(".swp")
class FileRow(val path: String, val size: Long)
class RepoInfo(val name: String, val url: String, val priv: Boolean)
class Device(val id: String, val name: String, val platform: String, val seen: Long)
class InFile(val name: String, val size: Long, val sha: String, val from: String, val label: String)

fun autoPkg(name: String): String {
    var x = name.lowercase().filter { it in 'a'..'z' || it in '0'..'9' }
    if (x.isEmpty()) x = "app"
    if (x[0].isDigit()) x = "a$x"
    return "com.c2a.$x"
}

class AppState(val ctx: Context) {
    private val p = ctx.getSharedPreferences("c2a", 0)

    var screen by mutableStateOf("splash")
    var prev = "home"
    var showSheet by mutableStateOf(false)
    var busy by mutableStateOf(false)
    var mode by mutableStateOf("apk") // push | apk

    var projName by mutableStateOf("")
    var projInfo by mutableStateOf("")

    var login by mutableStateOf(p.getString("login", "")!!)
    var token by mutableStateOf(Secure.load(ctx))
    var repoUrl by mutableStateOf(p.getString("repo", "")!!)

    var appName by mutableStateOf("My App")
    var pkg by mutableStateOf("")
    var version by mutableStateOf(p.getString("ver", "1.0.0")!!)
    var splash by mutableStateOf(p.getBoolean("splash", true))
    var full by mutableStateOf(p.getBoolean("full", false))
    var icon by mutableStateOf<ByteArray?>(null)
    var commitMsg by mutableStateOf("")
    var clean by mutableStateOf(false)
    val files = mutableStateListOf<FileRow>()
    val excluded = mutableStateListOf<String>()
    val repos = mutableStateListOf<RepoInfo>()
    val devices = mutableStateListOf<Device>()
    val inbox = mutableStateListOf<InFile>()
    val deviceId: String get() = p.getString("did", null) ?: java.util.UUID.randomUUID().toString().take(8).also { p.edit().putString("did", it).apply() }
    val deviceName: String get() = android.os.Build.MODEL ?: "Android"
    var showRepos by mutableStateOf(false)
    var showNewRepo by mutableStateOf(false)
    var repoNote by mutableStateOf("")

    var progress by mutableStateOf(0f)
    var status by mutableStateOf("")
    var error by mutableStateOf<String?>(null)
    val steps = mutableStateMapOf<String, String>()
    var resultUrl = ""
    var apk: File? = null

    val stageDir get() = File(ctx.cacheDir, "stage")
    val scope = CoroutineScope(SupervisorJob() + Dispatchers.Main)

    fun save() {
        p.edit().putString("repo", repoUrl).putString("ver", version)
            .putBoolean("splash", splash).putBoolean("full", full).apply()
    }

    fun toast(s: String) = Handler(Looper.getMainLooper()).post { Toast.makeText(ctx, tr(s), Toast.LENGTH_LONG).show() }

    fun openSettings() { prev = screen; screen = "settings" }

    init { Th.black = p.getBoolean("black", true); Th.ru = p.getBoolean("ru", true) }
    fun setBlack(v: Boolean) { Th.black = v; p.edit().putBoolean("black", v).apply() }
    fun setRu(v: Boolean) { Th.ru = v; p.edit().putBoolean("ru", v).apply() }

    // при закрытии приложения всё останавливается, фоновых служб нет
    fun shutdown() { scope.cancel() }

    fun back() {
        when (screen) {
            "settings" -> screen = prev
            "choose" -> screen = "home"
            "repo", "apk", "files" -> screen = "choose"
            "working" -> screen = if (mode == "push") "repo" else "apk"
            else -> screen = "home"
        }
    }

    private fun launchIo(b: suspend () -> Unit) {
        scope.launch(Dispatchers.IO) {
            busy = true
            try { b() } catch (e: Exception) { toast(e.message ?: e.toString()) } finally { busy = false }
        }
    }

    // ───── импорт: папка / ZIP -> файлы в stageDir ─────
    private fun resetStage() { stageDir.deleteRecursively(); stageDir.mkdirs() }

    fun importTree(uri: Uri) = launchIo {
        resetStage()
        val root = DocumentFile.fromTreeUri(ctx, uri) ?: throw IOException("Cannot open folder")
        copyDoc(root, stageDir)
        finishImport(root.name ?: "Project")
    }

    private fun copyDoc(d: DocumentFile, out: File) {
        out.mkdirs()
        for (f in d.listFiles()) {
            val n = f.name ?: continue
            if (junk(n)) continue
            if (f.isDirectory) {
                if (n !in SKIP_DIRS) copyDoc(f, File(out, n))
            } else {
                ctx.contentResolver.openInputStream(f.uri)?.use { i -> File(out, n).outputStream().use { o -> i.copyTo(o) } }
            }
        }
    }

    fun importZip(uri: Uri) = launchIo {
        resetStage()
        var name = "Project"
        ctx.contentResolver.query(uri, null, null, null, null)?.use { c ->
            if (c.moveToFirst()) {
                val i = c.getColumnIndex(OpenableColumns.DISPLAY_NAME)
                if (i >= 0) name = c.getString(i).substringBeforeLast('.')
            }
        }
        val root = stageDir.canonicalPath + File.separator
        val input = ctx.contentResolver.openInputStream(uri) ?: throw IOException("Cannot open ZIP")
        ZipInputStream(input.buffered()).use { z ->
            var e = z.nextEntry
            while (e != null) {
                val entryName = e.name.replace('\\', '/')
                val parts = entryName.split('/')
                if (!e.isDirectory && parts.none { it in SKIP_DIRS } && !junk(parts.last())) {
                    val out = File(stageDir, entryName)
                    if (!out.canonicalPath.startsWith(root)) throw IOException("Bad path in ZIP")
                    out.parentFile?.mkdirs()
                    out.outputStream().use { o -> z.copyTo(o) }
                }
                e = z.nextEntry
            }
        }
        flatten()
        finishImport(name)
    }

    private fun flatten() {
        val kids = stageDir.listFiles() ?: return
        if (kids.size == 1 && kids[0].isDirectory) {
            val tmp = File(ctx.cacheDir, "stage_tmp")
            tmp.deleteRecursively()
            kids[0].renameTo(tmp)
            stageDir.deleteRecursively()
            tmp.renameTo(stageDir)
        }
    }

    private fun finishImport(name: String) {
        val files = stageDir.walkTopDown().filter { it.isFile }.toList()
        if (files.isEmpty()) throw IOException("No files found")
        val size = files.sumOf { it.length() }
        projInfo = "%.1f MB · %d files".format(size / 1048576.0, files.size)
        this.files.clear(); excluded.clear(); commitMsg = ""
        this.files.addAll(files.sortedBy { it.path }.map { FileRow(it.relativeTo(stageDir).invariantSeparatorsPath, it.length()) })
        projName = name
        appName = name
        pkg = ""
        icon = null
        screen = "choose"
    }

    fun setIcon(uri: Uri) = launchIo {
        // ImageDecoder сам учитывает поворот (EXIF) и понимает JPG/PNG/WebP/HEIC
        val bmp = ImageDecoder.decodeBitmap(ImageDecoder.createSource(ctx.contentResolver, uri)) { dec, _, _ ->
            dec.allocator = ImageDecoder.ALLOCATOR_SOFTWARE
        }
        val side = minOf(bmp.width, bmp.height)
        val sq = Bitmap.createBitmap(bmp, (bmp.width - side) / 2, (bmp.height - side) / 2, side, side)
        val s = Bitmap.createScaledBitmap(sq, 256, 256, true)
        icon = ByteArrayOutputStream().also { s.compress(Bitmap.CompressFormat.PNG, 100, it) }.toByteArray()
    }

    // ───── настройки GitHub ─────
    fun saveAuth(l: String, t: String) = launchIo {
        val newTok = t.trim().ifEmpty { token }
        if (newTok.isEmpty()) throw IOException("Enter your GitHub token")
        val who = Gh.verify(newTok)
        login = l.trim().ifEmpty { who }
        p.edit().putString("login", login).apply()
        Secure.save(ctx, newTok)
        token = newTok
        if (login.equals(who, true)) toast("Connected as $who") else toast("Token belongs to $who")
        screen = prev
    }

    fun removeToken() { Secure.save(ctx, ""); token = ""; toast("Token removed") }

    // ───── репозитории ─────
    fun loadRepos() = launchIo { val l = Gh.listRepos(token); repos.clear(); repos.addAll(l) }
    fun refreshNote() = launchIo { repoNote = Gh.lastCommit(token, Gh.slug(repoUrl, login) ?: "") }
    fun pickRepo(r: RepoInfo) { repoUrl = r.url; showRepos = false; refreshNote() }

    // ───── устройства одного аккаунта: связь через приватный репозиторий c2a-sync ─────
    fun syncRefresh() = launchIo { Gh.syncRefresh(this@AppState) }

    private fun nameOf(uri: Uri): String {
        var n = "file"
        ctx.contentResolver.query(uri, null, null, null, null)?.use { c ->
            if (c.moveToFirst()) { val i = c.getColumnIndex(OpenableColumns.DISPLAY_NAME); if (i >= 0) n = c.getString(i) }
        }
        return n
    }

    fun sendFile(to: Device, uri: Uri) = launchIo {
        val data = ctx.contentResolver.openInputStream(uri)!!.use { it.readBytes() }
        Gh.send(this@AppState, to.id, nameOf(uri), data)
        toast("Sent to ${to.name}")
    }

    fun sendProject(to: Device) = launchIo {
        val bo = ByteArrayOutputStream()
        ZipOutputStream(bo).use { z ->
            for (f in files) if (f.path !in excluded) {
                z.putNextEntry(ZipEntry(f.path)); File(stageDir, f.path).inputStream().use { it.copyTo(z) }; z.closeEntry()
            }
        }
        Gh.send(this@AppState, to.id, projName.replace(' ', '_') + ".zip", bo.toByteArray())
        toast("Sent to ${to.name}")
    }

    fun receive(f: InFile) = launchIo {
        val out = File(ctx.cacheDir, "recv.bin")
        Gh.receive(this@AppState, f, out)
        val v = ContentValues().apply {
            put(MediaStore.Downloads.DISPLAY_NAME, f.label)
            put(MediaStore.Downloads.MIME_TYPE, java.net.URLConnection.guessContentTypeFromName(f.label) ?: "application/octet-stream")
            put(MediaStore.Downloads.RELATIVE_PATH, Environment.DIRECTORY_DOWNLOADS)
        }
        ctx.contentResolver.insert(MediaStore.Downloads.EXTERNAL_CONTENT_URI, v)?.let { u ->
            ctx.contentResolver.openOutputStream(u)?.use { o -> out.inputStream().use { i -> i.copyTo(o) } }
        }
        out.delete()
        toast("Saved: Downloads/${f.label}")
        Gh.syncRefresh(this@AppState)
    }
    fun createRepo(name: String, priv: Boolean, desc: String) = launchIo {
        repoUrl = Gh.createRepo(token, name, priv, desc)
        showNewRepo = false; repoNote = "New empty repository"
        toast("Repository created")
    }

    // ───── действия ─────
    private fun begin(m: String) {
        save(); mode = m; error = null; progress = 0f; status = ""; steps.clear(); screen = "working"
    }

    fun startPush() {
        begin("push")
        scope.launch(Dispatchers.IO) {
            try {
                val r = runInterruptible { Gh.push(this@AppState, false) }
                resultUrl = "https://github.com/${r.slug}/tree/${r.branch}"
                screen = "pushed"
            } catch (e: Exception) { error = e.message ?: e.toString() }
        }
    }

    fun startBuild() {
        begin("apk")
        scope.launch(Dispatchers.IO) {
            try { runInterruptible { Gh.build(this@AppState) }; screen = "done" }
            catch (e: Exception) { error = e.message ?: e.toString() }
        }
    }

    fun reset() {
        projName = ""; stageDir.deleteRecursively(); steps.clear(); error = null; icon = null; screen = "home"
    }

    fun openUrl(u: String) {
        ctx.startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(u)).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
    }

    fun installApk() {
        val f = apk ?: return
        val name = appName.replace(Regex("[^\\w.-]"), "_") + "-" + version + ".apk"
        val v = ContentValues().apply {
            put(MediaStore.Downloads.DISPLAY_NAME, name)
            put(MediaStore.Downloads.MIME_TYPE, "application/vnd.android.package-archive")
            put(MediaStore.Downloads.RELATIVE_PATH, Environment.DIRECTORY_DOWNLOADS)
        }
        ctx.contentResolver.insert(MediaStore.Downloads.EXTERNAL_CONTENT_URI, v)?.let { u ->
            ctx.contentResolver.openOutputStream(u)?.use { o -> f.inputStream().use { i -> i.copyTo(o) } }
        }
        toast("Saved: Downloads/$name")
        val uri = FileProvider.getUriForFile(ctx, "${ctx.packageName}.fp", f)
        ctx.startActivity(
            Intent(Intent.ACTION_VIEW).setDataAndType(uri, "application/vnd.android.package-archive")
                .addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION or Intent.FLAG_ACTIVITY_NEW_TASK)
        )
    }
}

data class Resp(val code: Int, val text: String, val retry: Int = 0)
class Item(val path: String, val size: Long, val read: () -> ByteArray)
class PushResult(val slug: String, val branch: String, val sha: String)

object Gh {
    private const val WF = ".github/workflows/build-apk.yml"
    private const val MAX_FILE = 20L * 1024 * 1024
    private const val INLINE_MAX = 2 * 1024 * 1024
    private const val BATCH_BYTES = 2_500_000L
    private const val BATCH_COUNT = 300
    private val SECRET = Regex("ghp_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{30,}|gho_[A-Za-z0-9]{30,}|-----BEGIN [A-Z ]*PRIVATE KEY-----")

    private fun req(m: String, url: String, tok: String, body: String? = null): Resp {
        if (Thread.currentThread().isInterrupted) throw InterruptedException("cancelled")
        val c = URL(url).openConnection() as HttpURLConnection
        c.requestMethod = m
        c.connectTimeout = 30000
        c.readTimeout = 120000
        c.setRequestProperty("Authorization", "Bearer $tok")
        c.setRequestProperty("Accept", "application/vnd.github+json")
        c.setRequestProperty("X-GitHub-Api-Version", "2022-11-28")
        if (body != null) {
            val b = body.toByteArray()
            c.doOutput = true
            c.setFixedLengthStreamingMode(b.size)
            c.setRequestProperty("Content-Type", "application/json")
            c.outputStream.use { it.write(b) }
        }
        val code = c.responseCode
        val text = (if (code < 400) c.inputStream else c.errorStream)?.bufferedReader()?.use { it.readText() } ?: ""
        val retry = c.getHeaderField("Retry-After")?.toIntOrNull() ?: 0
        c.disconnect()
        return Resp(code, text, retry)
    }

    // с повторами при лимитах GitHub
    private fun call(m: String, url: String, tok: String, body: String? = null): Resp {
        var r = req(m, url, tok, body)
        var tries = 0
        while ((r.code == 429 || (r.code == 403 && r.text.contains("rate limit", true)) || r.code in 500..503) && tries < 6) {
            val wait = if (r.code >= 500) 3000L else maxOf(r.retry, 30) * 1000L
            Thread.sleep(wait)
            r = req(m, url, tok, body)
            tries++
        }
        return r
    }

    fun verify(tok: String): String {
        val r = req("GET", "https://api.github.com/user", tok)
        if (r.code != 200) throw IOException("GitHub rejected the token (${r.code})")
        return JSONObject(r.text).getString("login")
    }

    fun slug(input: String, login: String): String? {
        val u = input.trim().trimEnd('/')
        val m = Regex("^(?:https?://)?(?:www\\.)?github\\.com/([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+?)(?:\\.git)?$").find(u)
        if (m != null) return m.groupValues[1] + "/" + m.groupValues[2]
        if (Regex("^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$").matches(u)) return u.removeSuffix(".git")
        if (login.isNotBlank() && Regex("^[A-Za-z0-9_.-]+$").matches(u)) return login + "/" + u.removeSuffix(".git")
        return null
    }

    private fun asText(b: ByteArray): String? {
        if (b.any { it.toInt() == 0 }) return null
        return try {
            Charsets.UTF_8.newDecoder()
                .onMalformedInput(CodingErrorAction.REPORT)
                .onUnmappableCharacter(CodingErrorAction.REPORT)
                .decode(ByteBuffer.wrap(b)).toString()
        } catch (e: CharacterCodingException) { null }
    }

    private fun bytesItem(path: String, b: ByteArray) = Item(path, b.size.toLong()) { b }

    private fun builderItems(ctx: Context, path: String, out: MutableMap<String, Item>) {
        val kids = ctx.assets.list(path)
        if (kids == null || kids.isEmpty()) {
            try {
                val b = ctx.assets.open(path).use { it.readBytes() }
                val rel = path.removePrefix("builder/")
                val mapped = when {
                    rel.startsWith("github/") -> ".github/" + rel.removePrefix("github/")
                    rel.startsWith("c2a/") -> ".c2a/" + rel.removePrefix("c2a/")
                    else -> rel
                }
                out[mapped] = bytesItem(mapped, b)
            } catch (e: IOException) { }
            return
        }
        for (k in kids) builderItems(ctx, "$path/$k", out)
    }

    fun push(s: AppState, withBuilder: Boolean): PushResult {
        fun prog(x: Float) { s.progress = if (withBuilder) x * 0.4f else x }
        val tok = s.token.trim()
        if (tok.isEmpty()) throw IOException("Add your GitHub token in Settings first")
        val slug = slug(s.repoUrl, s.login) ?: throw IOException("Repository link must look like https://github.com/USER/REPO.git")
        val base = "https://api.github.com/repos/$slug"

        s.status = "Connecting to GitHub…"; prog(0.02f)
        val r0 = req("GET", base, tok)
        if (r0.code == 401) throw IOException("GitHub rejected the token (401). Check Settings.")
        if (r0.code == 404) throw IOException("Repository $slug not found. Create it on GitHub first.")
        if (r0.code != 200) throw IOException("GitHub error ${r0.code}")
        val branch = JSONObject(r0.text).getString("default_branch")

        // что заливаем
        val items = LinkedHashMap<String, Item>()
        for (f in s.stageDir.walkTopDown().filter { it.isFile }) {
            val rel = f.relativeTo(s.stageDir).invariantSeparatorsPath
            if (rel in s.excluded) continue
            val nm = rel.substringAfterLast('/')
            if (nm == ".env" || nm.endsWith(".pem") || nm.endsWith(".jks") || nm.endsWith(".keystore"))
                throw IOException("Sensitive file in project: $rel. Remove it and try again.")
            items[rel] = Item(rel, f.length()) { f.readBytes() }
        }
        if (withBuilder) {
            val pkg = s.pkg.trim().ifEmpty { autoPkg(s.appName) }
            if (!Regex("[a-z][a-z0-9_]*(\\.[a-z][a-z0-9_]*)+").matches(pkg)) throw IOException("Package must look like com.name.app")
            if (!Regex("[0-9A-Za-z._-]+").matches(s.version)) throw IOException("Version: only letters, digits, . _ -")
            builderItems(s.ctx, "builder", items)
            val cfg = JSONObject().put("name", s.appName).put("package", pkg).put("version", s.version)
                .put("splash", s.splash).put("fullscreen", s.full).put("icon", s.icon != null).toString().toByteArray()
            items[".c2a/config.json"] = bytesItem(".c2a/config.json", cfg)
            s.icon?.let { items[".c2a/icon.img"] = bytesItem(".c2a/icon.img", it) }
        }
        if (items.isEmpty()) throw IOException("Nothing to upload")

        // последний коммит ветки (или первый коммит, если репозиторий пустой)
        val parent: String
        val baseTree: String?
        val r1 = req("GET", "$base/git/ref/heads/$branch", tok)
        if (r1.code == 200) {
            parent = JSONObject(r1.text).getJSONObject("object").getString("sha")
            val rc = req("GET", "$base/git/commits/$parent", tok)
            if (rc.code != 200) throw IOException("Cannot read repository (${rc.code})")
            baseTree = if (s.clean) null else JSONObject(rc.text).getJSONObject("tree").getString("sha")
        } else {
            val init = JSONObject().put("message", "Initial commit")
                .put("content", Base64.encodeToString("c2a\n".toByteArray(), Base64.NO_WRAP)).toString()
            val r2 = req("PUT", "$base/contents/.gitkeep", tok, init)
            if (r2.code !in 200..201) throw IOException("Cannot initialise empty repository (${r2.code})")
            parent = JSONObject(r2.text).getJSONObject("commit").getString("sha")
            baseTree = null
        }

        // файлы: текст — прямо в дерево, бинарники — через blobs; дерево собираем порциями
        var tree: String? = baseTree
        val batch = ArrayList<JSONObject>()
        var batchBytes = 0L
        fun flush() {
            if (batch.isEmpty()) return
            val arr = JSONArray()
            for (e in batch) arr.put(e)
            val o = JSONObject()
            tree?.let { o.put("base_tree", it) }
            o.put("tree", arr)
            val rt = call("POST", "$base/git/trees", tok, o.toString())
            if (rt.code != 201) throw IOException("Cannot create tree (${rt.code}): ${rt.text.take(160)}")
            tree = JSONObject(rt.text).getString("sha")
            batch.clear(); batchBytes = 0L
        }

        val total = items.size
        var n = 0
        for (item in items.values) {
            if (item.size > MAX_FILE) throw IOException("File is larger than 20 MB: ${item.path}")
            val b = item.read()
            val text = if (b.isNotEmpty() && b.size <= INLINE_MAX) asText(b) else null
            val entry = JSONObject().put("path", item.path).put("mode", modeOf(item.path)).put("type", "blob")
            if (text != null) {
                if (text.contains(tok) || SECRET.containsMatchIn(text))
                    throw IOException("A token/secret key was found in ${item.path}. Upload stopped.")
                entry.put("content", text)
                batchBytes += text.length
            } else {
                val body = JSONObject().put("content", Base64.encodeToString(b, Base64.NO_WRAP)).put("encoding", "base64").toString()
                val rb = call("POST", "$base/git/blobs", tok, body)
                if (rb.code != 201) throw IOException("Upload failed for ${item.path} (${rb.code})")
                entry.put("sha", JSONObject(rb.text).getString("sha"))
            }
            batch.add(entry)
            if (batchBytes >= BATCH_BYTES || batch.size >= BATCH_COUNT) flush()
            n++
            s.status = "Uploading files… $n/$total"
            prog(0.05f + 0.8f * n / total)
        }
        flush()
        val finalTree = tree ?: throw IOException("Nothing to upload")

        s.status = "Creating commit…"; prog(0.9f)
        val msg = s.commitMsg.trim().ifEmpty { if (withBuilder) "Add project + APK builder (Code2APK)" else "Upload via Code2APK" }
        val cb = JSONObject().put("message", msg).put("tree", finalTree).put("parents", JSONArray().put(parent)).toString()
        val rcm = call("POST", "$base/git/commits", tok, cb)
        if (rcm.code != 201) throw IOException("Cannot create commit (${rcm.code}): ${rcm.text.take(160)}")
        val sha = JSONObject(rcm.text).getString("sha")
        val ru = call("PATCH", "$base/git/refs/heads/$branch", tok, JSONObject().put("sha", sha).toString())
        if (ru.code != 200) {
            val hint = if (ru.text.contains("workflow", true)) " The token needs the 'workflow' permission." else ""
            throw IOException("Cannot update branch (${ru.code}).$hint ${ru.text.take(120)}")
        }
        prog(1f)
        return PushResult(slug, branch, sha)
    }

    private const val SYNC = "c2a-sync"
    private fun b64(b: ByteArray) = Base64.encodeToString(b, Base64.NO_WRAP)

    private fun syncBase(s: AppState): String {
        val tok = s.token.trim()
        if (tok.isEmpty()) throw IOException("Add your GitHub token in Settings first")
        val base = "https://api.github.com/repos/${verify(tok)}/$SYNC"
        val r = req("GET", base, tok)
        if (r.code == 404) {
            val c = req("POST", "https://api.github.com/user/repos", tok,
                JSONObject().put("name", SYNC).put("private", true).put("auto_init", true).put("description", "Code2APK device sync").toString())
            if (c.code != 201) throw IOException("Cannot create $SYNC (${c.code})")
            Thread.sleep(3000)
        } else if (r.code != 200) throw IOException("GitHub error ${r.code}")
        return base
    }

    fun syncRefresh(s: AppState) {
        val tok = s.token.trim()
        val base = syncBase(s)
        val id = s.deviceId
        val mine = "$base/contents/devices/$id.json"
        val cur = req("GET", mine, tok)
        val info = JSONObject().put("name", s.deviceName).put("platform", "android").put("seen", System.currentTimeMillis() / 1000).toString()
        val put = JSONObject().put("message", "seen").put("content", b64(info.toByteArray()))
        if (cur.code == 200) put.put("sha", JSONObject(cur.text).getString("sha"))
        req("PUT", mine, tok, put.toString())

        val ds = ArrayList<Device>()
        val dl = req("GET", "$base/contents/devices", tok)
        if (dl.code == 200) {
            val a = JSONArray(dl.text)
            for (i in 0 until a.length()) {
                val f = a.getJSONObject(i)
                val did = f.getString("name").removeSuffix(".json")
                if (did == id) continue
                val r = req("GET", f.getString("url"), tok)
                if (r.code != 200) continue
                val o = JSONObject(String(Base64.decode(JSONObject(r.text).getString("content"), Base64.DEFAULT)))
                ds.add(Device(did, o.optString("name", did), o.optString("platform", "?"), o.optLong("seen")))
            }
        }
        val ins = ArrayList<InFile>()
        val il = req("GET", "$base/contents/inbox/$id", tok)
        if (il.code == 200) {
            val a = JSONArray(il.text)
            for (i in 0 until a.length()) {
                val f = a.getJSONObject(i)
                val n = f.getString("name")
                val parts = n.split("__", limit = 3)
                ins.add(
                    if (parts.size == 3) InFile(n, f.getLong("size"), f.getString("sha"), parts[1], parts[2])
                    else InFile(n, f.getLong("size"), f.getString("sha"), "?", n)
                )
            }
        }
        s.devices.clear(); s.devices.addAll(ds); s.inbox.clear(); s.inbox.addAll(ins)
    }

    fun send(s: AppState, toId: String, fileName: String, data: ByteArray) {
        if (data.size > MAX_FILE) throw IOException("File is larger than 20 MB")
        val tok = s.token.trim()
        val base = syncBase(s)
        val safe = fileName.replace(Regex("[^\\w.-]"), "_")
        val from = s.deviceName.replace(Regex("[^\\w.-]"), "_").replace("__", "_")
        val name = "${System.currentTimeMillis() / 1000}__${from}__$safe"
        val r = call("PUT", "$base/contents/inbox/$toId/$name", tok, JSONObject().put("message", "send").put("content", b64(data)).toString())
        if (r.code !in 200..201) throw IOException("Send failed (${r.code})")
    }

    fun receive(s: AppState, f: InFile, out: File) {
        val tok = s.token.trim()
        val url = "${syncBase(s)}/contents/inbox/${s.deviceId}/${f.name}"
        val c = URL(url).openConnection() as HttpURLConnection
        c.setRequestProperty("Authorization", "Bearer $tok")
        c.setRequestProperty("Accept", "application/vnd.github.raw+json")
        if (c.responseCode != 200) throw IOException("Download failed (${c.responseCode})")
        c.inputStream.use { i -> out.outputStream().use { o -> i.copyTo(o) } }
        c.disconnect()
        req("DELETE", url, tok, JSONObject().put("message", "received").put("sha", f.sha).toString())
    }

    private fun modeOf(p: String): String {
        val n = p.substringAfterLast('/')
        return if (n == "gradlew" || n == "mvnw" || n.endsWith(".sh")) "100755" else "100644"
    }

    fun listRepos(tok: String): List<RepoInfo> {
        val out = ArrayList<RepoInfo>()
        for (pg in 1..3) {
            val r = req("GET", "https://api.github.com/user/repos?per_page=100&page=$pg&sort=pushed", tok)
            if (r.code != 200) throw IOException("Cannot load repositories (${r.code}). Check the token in Settings.")
            val a = JSONArray(r.text)
            for (i in 0 until a.length()) {
                val o = a.getJSONObject(i)
                out.add(RepoInfo(o.getString("full_name"), o.getString("clone_url"), o.getBoolean("private")))
            }
            if (a.length() < 100) break
        }
        return out
    }

    fun createRepo(tok: String, name: String, priv: Boolean, desc: String): String {
        val n = name.trim()
        if (!Regex("[A-Za-z0-9_.-]+").matches(n)) throw IOException("Name: letters, digits, . _ - only")
        val r = req("POST", "https://api.github.com/user/repos", tok, JSONObject().put("name", n).put("private", priv).put("description", desc).toString())
        if (r.code != 201) throw IOException("Cannot create repository (${r.code}): ${JSONObject(r.text).optString("message")}")
        return JSONObject(r.text).getString("clone_url")
    }

    fun lastCommit(tok: String, slug: String): String {
        if (tok.isEmpty() || slug.isEmpty()) return ""
        val r = req("GET", "https://api.github.com/repos/$slug/commits?per_page=1", tok)
        if (r.code == 409) return "Empty repository"
        if (r.code == 404) return "Repository not found"
        if (r.code != 200) return ""
        val a = JSONArray(r.text)
        if (a.length() == 0) return "Empty repository"
        val c = a.getJSONObject(0).getJSONObject("commit")
        return "Last commit: " + c.getString("message").lineSequence().first() + " · " + c.getJSONObject("committer").getString("date").take(10)
    }

    fun download(url: String, tok: String, out: File) {
        var u = url
        var auth = tok.isNotEmpty()
        repeat(6) {
            val c = URL(u).openConnection() as HttpURLConnection
            c.instanceFollowRedirects = false
            if (auth) c.setRequestProperty("Authorization", "Bearer $tok")
            c.setRequestProperty("Accept", "application/octet-stream")
            val code = c.responseCode
            if (code in 300..399) {
                u = c.getHeaderField("Location"); auth = false; c.disconnect(); return@repeat
            }
            if (code >= 400) throw IOException("Download HTTP $code")
            c.inputStream.use { i -> out.outputStream().use { o -> i.copyTo(o) } }
            return
        }
        throw IOException("Too many redirects")
    }

    fun build(s: AppState) {
        val r = push(s, true)
        val tok = s.token.trim()
        val base = "https://api.github.com/repos/${r.slug}"

        s.status = "Starting build…"; s.progress = 0.4f
        var code = 0
        for (i in 0 until 8) {
            val d = req("POST", "$base/actions/workflows/build-apk.yml/dispatches", tok, JSONObject().put("ref", r.branch).toString())
            code = d.code
            if (code == 204) break
            Thread.sleep(5000)
        }
        if (code != 204) throw IOException("Cannot start the build ($code). Enable Actions in the repository and give the token the 'workflow' permission.")

        var runId = 0L
        var runUrl = ""
        for (i in 0 until 30) {
            Thread.sleep(4000)
            val q = req("GET", "$base/actions/runs?head_sha=${r.sha}&event=workflow_dispatch&per_page=10", tok)
            if (q.code == 200) {
                val a = JSONObject(q.text).getJSONArray("workflow_runs")
                var best = ""
                for (k in 0 until a.length()) {
                    val x = a.getJSONObject(k)
                    val created = x.getString("created_at")
                    if (x.optString("path") == WF && created > best) { best = created; runId = x.getLong("id"); runUrl = x.getString("html_url") }
                }
            }
            if (runId != 0L) break
        }
        if (runId == 0L) throw IOException("Build run not found. Check the Actions tab of the repository.")

        s.status = "Generating APK…"
        var finished = false
        for (i in 0 until 600) {
            Thread.sleep(4000)
            val q = req("GET", "$base/actions/runs/$runId/jobs", tok)
            if (q.code != 200) continue
            val jobs = JSONObject(q.text).getJSONArray("jobs")
            if (jobs.length() == 0) continue
            val j = jobs.getJSONObject(0)
            val st = j.getJSONArray("steps")
            var done = 0
            for (k in 0 until st.length()) {
                val x = st.getJSONObject(k)
                val completed = x.getString("status") == "completed"
                if (completed) done++
                s.steps[x.getString("name")] = if (completed) "done" else x.getString("status")
            }
            s.progress = 0.4f + 0.58f * done / maxOf(1, st.length())
            if (j.getString("status") == "completed") {
                if (j.optString("conclusion") != "success") throw IOException("Build failed. Logs: $runUrl")
                finished = true
                break
            }
        }
        if (!finished) throw IOException("Timeout waiting for the build. Logs: $runUrl")

        s.status = "Downloading APK…"
        val rr = req("GET", "$base/actions/runs/$runId", tok)
        val num = JSONObject(rr.text).getInt("run_number")
        val rel = req("GET", "$base/releases/tags/apk-$num", tok)
        if (rel.code != 200) throw IOException("Release not found (${rel.code})")
        val assetUrl = JSONObject(rel.text).getJSONArray("assets").getJSONObject(0).getString("url")
        val dir = File(s.ctx.cacheDir, "apk").apply { mkdirs() }
        val out = File(dir, "app.apk")
        download(assetUrl, tok, out)
        s.apk = out
        s.progress = 1f
    }
}
