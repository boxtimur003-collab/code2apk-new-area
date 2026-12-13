package com.code2apk

import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.SystemBarStyle
import androidx.activity.compose.BackHandler
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.animation.core.animateFloatAsState
import androidx.compose.foundation.*
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.material.icons.filled.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.*
import androidx.compose.ui.draw.*
import androidx.compose.ui.geometry.CornerRadius
import androidx.compose.ui.graphics.*
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.text.input.VisualTransformation
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.*
import androidx.compose.ui.window.Dialog
import kotlinx.coroutines.delay

val Bg = Color(0xFF0B0618)
val Surf = Color(0xFF17102E)
val Line = Color(0xFF2B2252)
val Pri = Color(0xFF7C3AED)
val PriL = Color(0xFFA855F7)
val Muted = Color(0xFF9A93B8)
val Ok = Color(0xFF22C55E)
val Blue = Color(0xFF3B6CF6)
val Grad = Brush.horizontalGradient(listOf(Color(0xFF7C3AED), Color(0xFF9333EA)))

class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        enableEdgeToEdge(
            statusBarStyle = SystemBarStyle.dark(android.graphics.Color.TRANSPARENT),
            navigationBarStyle = SystemBarStyle.dark(android.graphics.Color.TRANSPARENT)
        )
        val st = AppState(applicationContext)
        setContent {
            MaterialTheme(colorScheme = darkColorScheme(primary = Pri, background = Bg, surface = Surf)) {
                Box(Modifier.fillMaxSize().background(Bg).systemBarsPadding()) { App(st) }
            }
        }
    }
}

@Composable
fun App(s: AppState) {
    BackHandler(s.screen in listOf("settings", "choose", "repo", "apk", "files") || (s.screen == "working" && s.error != null)) { s.back() }
    val tree = rememberLauncherForActivityResult(ActivityResultContracts.OpenDocumentTree()) { u ->
        s.showSheet = false; if (u != null) s.importTree(u)
    }
    val zipL = rememberLauncherForActivityResult(ActivityResultContracts.OpenDocument()) { u ->
        s.showSheet = false; if (u != null) s.importZip(u)
    }
    when (s.screen) {
        "splash" -> Splash(s)
        "home" -> Home(s)
        "settings" -> Settings(s)
        "choose" -> Choose(s)
        "repo" -> RepoScreen(s)
        "apk" -> ApkScreen(s)
        "files" -> FilesScreen(s)
        "working" -> Working(s)
        "pushed" -> Pushed(s)
        "done" -> Done(s)
    }
    if (s.showSheet) TypeSheet(s, { tree.launch(null) }, { zipL.launch(arrayOf("application/zip", "application/x-zip-compressed", "application/octet-stream")) })
}

// ───── общие компоненты ─────
@Composable
fun PBtn(text: String, icon: ImageVector? = null, onClick: () -> Unit) {
    Row(
        Modifier.fillMaxWidth().height(54.dp).clip(RoundedCornerShape(16.dp)).background(Grad).clickable(onClick = onClick),
        Arrangement.Center, Alignment.CenterVertically
    ) {
        if (icon != null) { Icon(icon, null, tint = Color.White); Spacer(Modifier.width(10.dp)) }
        Text(text, color = Color.White, fontWeight = FontWeight.SemiBold, fontSize = 16.sp)
    }
}

@Composable
fun OBtn(text: String, icon: ImageVector? = null, modifier: Modifier = Modifier.fillMaxWidth(), onClick: () -> Unit) {
    val sh = RoundedCornerShape(16.dp)
    Row(
        modifier.height(54.dp).clip(sh).background(Surf).border(1.dp, Line, sh).clickable(onClick = onClick),
        Arrangement.Center, Alignment.CenterVertically
    ) {
        if (icon != null) { Icon(icon, null, tint = Muted); Spacer(Modifier.width(10.dp)) }
        Text(text, color = Color.White, fontSize = 15.sp)
    }
}

@Composable
fun Panel(modifier: Modifier = Modifier, content: @Composable ColumnScope.() -> Unit) {
    val sh = RoundedCornerShape(18.dp)
    Column(modifier.clip(sh).background(Surf).border(1.dp, Line, sh).padding(14.dp), content = content)
}

@Composable
fun Field(label: String, v: String, pw: Boolean = false, onChange: (String) -> Unit) {
    Column(Modifier.padding(bottom = 10.dp)) {
        Text(label, color = Color.White, fontSize = 14.sp, modifier = Modifier.padding(bottom = 6.dp))
        OutlinedTextField(
            v, onChange, Modifier.fillMaxWidth(), singleLine = true, shape = RoundedCornerShape(12.dp),
            visualTransformation = if (pw) PasswordVisualTransformation() else VisualTransformation.None,
            colors = OutlinedTextFieldDefaults.colors(
                focusedBorderColor = PriL, unfocusedBorderColor = Line,
                focusedContainerColor = Bg, unfocusedContainerColor = Bg
            )
        )
    }
}

@Composable
fun ToggleRow(t: String, v: Boolean, on: (Boolean) -> Unit) {
    Row(Modifier.fillMaxWidth().padding(vertical = 4.dp), Arrangement.SpaceBetween, Alignment.CenterVertically) {
        Text(t, color = Color.White)
        Switch(v, on, colors = SwitchDefaults.colors(checkedTrackColor = Pri, checkedThumbColor = Color.White))
    }
}

@Composable
fun TopBar(title: String, onBack: (() -> Unit)?) {
    Row(Modifier.fillMaxWidth().padding(bottom = 12.dp), verticalAlignment = Alignment.CenterVertically) {
        if (onBack != null) IconButton(onBack) { Icon(Icons.AutoMirrored.Filled.ArrowBack, null, tint = Color.White) }
        Text(title, color = Color.White, fontSize = 22.sp, fontWeight = FontWeight.SemiBold, modifier = Modifier.padding(start = if (onBack == null) 8.dp else 4.dp))
    }
}

@Composable
fun Opt(icon: ImageVector, t: String, sub: String, onClick: () -> Unit) {
    val sh = RoundedCornerShape(16.dp)
    Row(
        Modifier.fillMaxWidth().padding(top = 10.dp).clip(sh).background(Bg).border(1.dp, Line, sh).clickable(onClick = onClick).padding(14.dp),
        verticalAlignment = Alignment.CenterVertically
    ) {
        Icon(icon, null, tint = Blue, modifier = Modifier.size(36.dp))
        Column(Modifier.padding(start = 14.dp)) {
            Text(t, color = Color.White, fontWeight = FontWeight.SemiBold)
            Text(sub, color = Muted, fontSize = 13.sp)
        }
    }
}

@Composable
fun ProjCard(s: AppState) {
    Panel(Modifier.fillMaxWidth()) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Icon(Icons.Default.Folder, null, tint = Color(0xFF3B82F6), modifier = Modifier.size(42.dp))
            Column(Modifier.weight(1f).padding(start = 12.dp)) {
                Text(s.projName, color = Color.White, fontWeight = FontWeight.SemiBold)
                Text(s.projInfo, color = Muted, fontSize = 13.sp)
            }
            IconButton({ s.reset() }) { Icon(Icons.Default.Close, null, tint = Color.White) }
        }
    }
}

// ───── экраны ─────
@Composable
fun Splash(s: AppState) {
    LaunchedEffect(Unit) { delay(1800); s.screen = "home" }
    Box(Modifier.fillMaxSize().background(Brush.verticalGradient(listOf(Color(0xFF1E0B4A), Bg)))) {
        Column(Modifier.align(Alignment.Center), horizontalAlignment = Alignment.CenterHorizontally) {
            Text("</>", color = PriL, fontSize = 76.sp, fontWeight = FontWeight.Bold)
            Row {
                Text("Code2", color = Color.White, fontSize = 40.sp, fontWeight = FontWeight.Bold)
                Text("APK", color = PriL, fontSize = 40.sp, fontWeight = FontWeight.Bold)
            }
            Text("Your Code. Android App.", color = Muted, modifier = Modifier.padding(top = 6.dp))
        }
        CircularProgressIndicator(Modifier.align(Alignment.BottomCenter).padding(bottom = 60.dp).size(32.dp), color = PriL, strokeWidth = 3.dp)
    }
}

@Composable
fun Home(s: AppState) {
    Column(Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(20.dp)) {
        Row(Modifier.fillMaxWidth(), Arrangement.SpaceBetween, Alignment.CenterVertically) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Text("</>", color = PriL, fontSize = 22.sp, fontWeight = FontWeight.Bold)
                Spacer(Modifier.width(8.dp))
                Text("Code2APK", color = Color.White, fontSize = 22.sp, fontWeight = FontWeight.SemiBold)
            }
            IconButton({ s.openSettings() }) { Icon(Icons.Default.Settings, null, tint = Color.White) }
        }
        Spacer(Modifier.height(24.dp))
        val dash = PathEffect.dashPathEffect(floatArrayOf(14f, 10f))
        Column(
            Modifier.fillMaxWidth().height(250.dp).clip(RoundedCornerShape(20.dp)).clickable { s.showSheet = true }
                .drawBehind { drawRoundRect(PriL, style = Stroke(2f, pathEffect = dash), cornerRadius = CornerRadius(50f)) }
                .padding(20.dp),
            Arrangement.Center, Alignment.CenterHorizontally
        ) {
            if (s.busy) CircularProgressIndicator(Modifier.size(64.dp), color = PriL)
            else Icon(Icons.Default.DriveFolderUpload, null, tint = PriL, modifier = Modifier.size(72.dp))
            Spacer(Modifier.height(14.dp))
            Text("Upload Your Project", color = Color.White, fontSize = 22.sp, fontWeight = FontWeight.SemiBold)
            Text("Select a folder or ZIP archive\nwith your code", color = Muted, textAlign = TextAlign.Center, modifier = Modifier.padding(top = 6.dp))
        }
        Spacer(Modifier.height(20.dp))
        if (s.projName.isNotEmpty()) {
            ProjCard(s)
            Spacer(Modifier.height(16.dp))
            PBtn("Continue") { s.screen = "choose" }
        } else {
            PBtn("Select Folder or ZIP", Icons.Default.FolderOpen) { s.showSheet = true }
            if (s.token.isEmpty()) {
                Spacer(Modifier.height(16.dp))
                Panel(Modifier.fillMaxWidth()) {
                    Text("First add your GitHub login and token in Settings (gear icon).", color = Muted, fontSize = 13.sp)
                }
            }
            Spacer(Modifier.height(20.dp))
            Panel(Modifier.fillMaxWidth()) {
                Text("Supported:", color = Color.White, fontSize = 13.sp)
                Text("HTML · CSS · JS · React · Vue · Vite · Node · Gradle (native)", color = Muted, fontSize = 13.sp, modifier = Modifier.padding(top = 6.dp))
            }
        }
    }
}

@Composable
fun TypeSheet(s: AppState, onFiles: () -> Unit, onZip: () -> Unit) {
    Dialog({ s.showSheet = false }) {
        val sh = RoundedCornerShape(24.dp)
        Column(Modifier.clip(sh).background(Surf).border(1.dp, Line, sh).padding(18.dp)) {
            Row(Modifier.fillMaxWidth(), Arrangement.SpaceBetween, Alignment.CenterVertically) {
                Text("Select Project Type", color = Color.White, fontSize = 19.sp, fontWeight = FontWeight.SemiBold)
                Icon(Icons.Default.Close, null, tint = Color.White, modifier = Modifier.clickable { s.showSheet = false })
            }
            Opt(Icons.Default.Folder, "From Files", "Select a folder", onFiles)
            Opt(Icons.Default.FolderZip, "From ZIP Archive", "Select a ZIP file", onZip)
        }
    }
}

@Composable
fun Choose(s: AppState) {
    Column(Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(20.dp)) {
        TopBar("Project ready") { s.back() }
        ProjCard(s)
        Spacer(Modifier.height(20.dp))
        Text("What do you want to do?", color = Color.White, fontSize = 18.sp, fontWeight = FontWeight.SemiBold)
        Opt(Icons.Default.Description, "Review files", "${s.files.size - s.excluded.size} of ${s.files.size} files will be uploaded") { s.screen = "files" }
        Opt(Icons.Default.CloudUpload, "Just upload", "Push the files to a GitHub repository") { s.mode = "push"; s.screen = "repo" }
        Opt(Icons.Default.RocketLaunch, "Build APK", "Upload and get an Android app") { s.mode = "apk"; s.screen = "apk" }
    }
}

@Composable
fun RepoScreen(s: AppState) {
    Column(Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(20.dp)) {
        TopBar("Upload to GitHub") { s.back() }
        ProjCard(s)
        Spacer(Modifier.height(16.dp))
        RepoSection(s)
        Spacer(Modifier.height(18.dp))
        PBtn("Upload", Icons.Default.CloudUpload) { s.startPush() }
    }
}

@Composable
fun ApkScreen(s: AppState) {
    val iconL = rememberLauncherForActivityResult(ActivityResultContracts.GetContent()) { u -> if (u != null) s.setIcon(u) }
    val bmp = remember(s.icon) { s.icon?.let { android.graphics.BitmapFactory.decodeByteArray(it, 0, it.size).asImageBitmap() } }
    Column(Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(16.dp)) {
        TopBar("Build APK") { s.back() }
        Panel(Modifier.fillMaxWidth()) {
            Field("App Name", s.appName) { s.appName = it }
            Field("Version", s.version) { s.version = it.trim() }
            Field("Package (empty = auto)", s.pkg) { s.pkg = it.trim() }
        }
        Spacer(Modifier.height(16.dp))
        Text("App Icon", color = Color.White, fontWeight = FontWeight.SemiBold)
        Row(Modifier.padding(vertical = 10.dp), verticalAlignment = Alignment.CenterVertically) {
            Box(Modifier.size(72.dp).clip(RoundedCornerShape(18.dp)).background(Grad), Alignment.Center) {
                if (bmp != null) Image(bmp, null, Modifier.fillMaxSize())
                else Text("</>", color = Color.White, fontSize = 24.sp, fontWeight = FontWeight.Bold)
            }
            Spacer(Modifier.width(14.dp))
            OBtn("Change Icon", null, Modifier.weight(1f)) { iconL.launch("image/*") }
        }
        Panel(Modifier.fillMaxWidth()) {
            ToggleRow("Enable Splash Screen", s.splash) { s.splash = it }
            ToggleRow("Enable Full Screen", s.full) { s.full = it }
        }
        Spacer(Modifier.height(16.dp))
        RepoSection(s)
        Spacer(Modifier.height(18.dp))
        PBtn("Build APK", Icons.Default.RocketLaunch) { s.startBuild() }
    }
}

@Composable
fun Settings(s: AppState) {
    var login by remember { mutableStateOf(s.login) }
    var tok by remember { mutableStateOf("") }
    Column(Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(16.dp)) {
        TopBar("Settings") { s.back() }
        Panel(Modifier.fillMaxWidth()) {
            Text("GitHub", color = Color.White, fontWeight = FontWeight.SemiBold, modifier = Modifier.padding(bottom = 10.dp))
            Field("Login", login) { login = it }
            Field(if (s.token.isNotEmpty()) "Token (saved - leave empty to keep)" else "Token", tok, true) { tok = it }
            Text("The token is stored encrypted on this device (Android Keystore) and is only sent to GitHub. Needs repo + workflow permissions.", color = Muted, fontSize = 12.sp)
        }
        Spacer(Modifier.height(18.dp))
        PBtn("Save Settings") { s.saveAuth(login, tok) }
        if (s.token.isNotEmpty()) {
            Spacer(Modifier.height(12.dp))
            OBtn("Remove token", Icons.Default.Delete) { s.removeToken() }
        }
    }
}

@Composable
fun StepRow(label: String, st: String?) {
    val sh = RoundedCornerShape(7.dp)
    val active = st == "done" || st == "in_progress"
    Row(Modifier.padding(vertical = 7.dp), verticalAlignment = Alignment.CenterVertically) {
        Box(
            Modifier.size(22.dp).clip(sh).background(if (st == "done") Blue else Color.Transparent)
                .border(2.dp, when (st) { "done" -> Blue; "in_progress" -> PriL; else -> Line }, sh),
            Alignment.Center
        ) { if (st == "done") Icon(Icons.Default.Check, null, tint = Color.White, modifier = Modifier.size(16.dp)) }
        Spacer(Modifier.width(14.dp))
        Text(label, color = if (active) Color.White else Muted)
    }
}

@Composable
fun Working(s: AppState) {
    val p by animateFloatAsState(s.progress, label = "p")
    Column(Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(20.dp), horizontalAlignment = Alignment.CenterHorizontally) {
        TopBar(if (s.mode == "push") "Uploading" else "Building APK", if (s.error != null) ({ s.back() }) else null)
        Spacer(Modifier.height(10.dp))
        Box(Modifier.size(200.dp), Alignment.Center) {
            Canvas(Modifier.fillMaxSize().padding(10.dp)) {
                drawArc(Line, 0f, 360f, false, style = Stroke(18f))
                drawArc(Brush.linearGradient(listOf(Pri, PriL)), -90f, 360f * p, false, style = Stroke(18f, cap = StrokeCap.Round))
            }
            Icon(if (s.mode == "push") Icons.Default.CloudUpload else Icons.Default.Settings, null, tint = Color.White, modifier = Modifier.size(56.dp))
        }
        Text("${(p * 100).toInt()}%", color = Color.White, fontSize = 40.sp, fontWeight = FontWeight.Bold, modifier = Modifier.padding(top = 14.dp))
        Text(if (s.error != null) "Failed" else s.status.ifEmpty { "Working…" }, color = Muted)
        Spacer(Modifier.height(24.dp))
        if (s.mode == "apk") {
            Column(Modifier.fillMaxWidth().padding(horizontal = 16.dp)) {
                StepRow("Parsing project files", s.steps["Parsing project files"])
                StepRow("Building resources", s.steps["Building resources"])
                StepRow("Compiling APK", s.steps["Compiling APK"])
                StepRow("Publishing", s.steps["Publishing"])
            }
            Spacer(Modifier.height(24.dp))
        }
        if (s.error != null) {
            Panel(Modifier.fillMaxWidth()) { Text(s.error!!, color = Color(0xFFFF6B6B)) }
            Spacer(Modifier.height(14.dp))
            Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                OBtn("Settings", null, Modifier.weight(1f)) { s.openSettings() }
                Box(Modifier.weight(1f)) { PBtn("Retry") { if (s.mode == "push") s.startPush() else s.startBuild() } }
            }
        } else {
            Panel(Modifier.fillMaxWidth()) {
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Icon(Icons.Default.Lightbulb, null, tint = PriL)
                    Text("Keep the app open. This may take a few minutes…", color = Muted, modifier = Modifier.padding(start = 12.dp))
                }
            }
        }
    }
}

@Composable
fun Pushed(s: AppState) {
    Column(Modifier.fillMaxSize().padding(24.dp), Arrangement.Center, Alignment.CenterHorizontally) {
        Box(Modifier.size(120.dp).clip(CircleShape).background(Ok), Alignment.Center) {
            Icon(Icons.Default.Check, null, tint = Color.White, modifier = Modifier.size(70.dp))
        }
        Text("Uploaded!", color = Color.White, fontSize = 28.sp, fontWeight = FontWeight.Bold, modifier = Modifier.padding(top = 24.dp))
        Text("Your files are on GitHub.", color = Muted, textAlign = TextAlign.Center, modifier = Modifier.padding(top = 8.dp, bottom = 28.dp))
        PBtn("Open on GitHub", Icons.Default.Link) { s.openUrl(s.resultUrl) }
        Spacer(Modifier.height(12.dp))
        OBtn("Done", Icons.Default.Refresh) { s.reset() }
    }
}

@Composable
fun Done(s: AppState) {
    Column(Modifier.fillMaxSize().padding(24.dp), Arrangement.Center, Alignment.CenterHorizontally) {
        Box(Modifier.size(120.dp).clip(CircleShape).background(Ok), Alignment.Center) {
            Icon(Icons.Default.Check, null, tint = Color.White, modifier = Modifier.size(70.dp))
        }
        Text("APK Ready!", color = Color.White, fontSize = 28.sp, fontWeight = FontWeight.Bold, modifier = Modifier.padding(top = 24.dp))
        Text("Your app has been successfully built.", color = Muted, textAlign = TextAlign.Center, modifier = Modifier.padding(top = 8.dp, bottom = 28.dp))
        PBtn("Download APK", Icons.Default.Download) { s.installApk() }
        Spacer(Modifier.height(12.dp))
        OBtn("Build Another", Icons.Default.Refresh) { s.reset() }
    }
}

@Composable
fun RepoSection(s: AppState) {
    Panel(Modifier.fillMaxWidth()) {
        Field("Repository link (ends with .git)", s.repoUrl) { s.repoUrl = it }
        Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
            OBtn("My repositories", Icons.Default.Folder, Modifier.weight(1f)) { s.showRepos = true; s.loadRepos() }
            OBtn("New repository", Icons.Default.Add, Modifier.weight(1f)) { s.showNewRepo = true }
        }
        if (s.repoNote.isNotEmpty()) Text(s.repoNote, color = Muted, fontSize = 12.sp, modifier = Modifier.padding(top = 8.dp))
        Spacer(Modifier.height(12.dp))
        Field("Commit message (empty = default)", s.commitMsg) { s.commitMsg = it }
        ToggleRow("Replace repo contents (removes other files)", s.clean) { s.clean = it }
    }
    if (s.showRepos) RepoDialog(s)
    if (s.showNewRepo) NewRepoDialog(s)
}

@Composable
fun RepoDialog(s: AppState) {
    var q by remember { mutableStateOf("") }
    Dialog({ s.showRepos = false }) {
        val sh = RoundedCornerShape(24.dp)
        Column(Modifier.clip(sh).background(Surf).border(1.dp, Line, sh).padding(18.dp)) {
            Text("My repositories", color = Color.White, fontSize = 19.sp, fontWeight = FontWeight.SemiBold, modifier = Modifier.padding(bottom = 10.dp))
            Field("Search", q) { q = it }
            if (s.busy && s.repos.isEmpty()) CircularProgressIndicator(color = PriL)
            LazyColumn(Modifier.heightIn(max = 320.dp)) {
                items(s.repos.filter { it.name.contains(q, true) }) { r ->
                    Row(Modifier.fillMaxWidth().clickable { s.pickRepo(r) }.padding(vertical = 10.dp), verticalAlignment = Alignment.CenterVertically) {
                        Icon(if (r.priv) Icons.Default.Lock else Icons.Default.Folder, null, tint = Muted)
                        Text(r.name, color = Color.White, modifier = Modifier.padding(start = 10.dp))
                    }
                }
            }
        }
    }
}

@Composable
fun NewRepoDialog(s: AppState) {
    var name by remember { mutableStateOf(s.projName.replace(' ', '-')) }
    var desc by remember { mutableStateOf("") }
    var priv by remember { mutableStateOf(true) }
    Dialog({ s.showNewRepo = false }) {
        val sh = RoundedCornerShape(24.dp)
        Column(Modifier.clip(sh).background(Surf).border(1.dp, Line, sh).padding(18.dp)) {
            Text("New repository", color = Color.White, fontSize = 19.sp, fontWeight = FontWeight.SemiBold, modifier = Modifier.padding(bottom = 12.dp))
            Field("Name", name) { name = it }
            Field("Description (optional)", desc) { desc = it }
            ToggleRow("Private", priv) { priv = it }
            Spacer(Modifier.height(10.dp))
            PBtn("Create") { s.createRepo(name, priv, desc) }
        }
    }
}

@Composable
fun FilesScreen(s: AppState) {
    Column(Modifier.fillMaxSize().padding(16.dp)) {
        TopBar("Files") { s.back() }
        Text("${s.files.size - s.excluded.size} of ${s.files.size} files will be uploaded", color = Muted, modifier = Modifier.padding(bottom = 8.dp))
        Row(Modifier.padding(bottom = 8.dp), horizontalArrangement = Arrangement.spacedBy(10.dp)) {
            OBtn("Select all", null, Modifier.weight(1f)) { s.excluded.clear() }
            OBtn("Select none", null, Modifier.weight(1f)) { s.excluded.clear(); s.excluded.addAll(s.files.map { it.path }) }
        }
        LazyColumn(Modifier.weight(1f)) {
            items(s.files) { f ->
                val on = f.path !in s.excluded
                Row(Modifier.fillMaxWidth().clickable { if (on) s.excluded.add(f.path) else s.excluded.remove(f.path) }.padding(vertical = 4.dp), verticalAlignment = Alignment.CenterVertically) {
                    Checkbox(on, { if (it) s.excluded.remove(f.path) else s.excluded.add(f.path) })
                    Column(Modifier.padding(start = 6.dp)) {
                        Text(f.path, color = Color.White, fontSize = 14.sp)
                        Text("%.1f KB".format(f.size / 1024.0), color = Muted, fontSize = 12.sp)
                    }
                }
            }
        }
        Spacer(Modifier.height(10.dp))
        PBtn("Done") { s.back() }
    }
}
