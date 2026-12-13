plugins { id("com.android.application") }
fun prop(n: String, d: String) = (project.findProperty(n) as String?) ?: d
android {
    namespace = "app.wrapper"
    compileSdk = 34
    defaultConfig {
        applicationId = prop("appId", "com.example.myapp")
        minSdk = 24
        targetSdk = 34
        versionCode = prop("verCode", "1").toInt()
        versionName = prop("verName", "1.0.0")
        resValue("string", "app_name", prop("appName", "My App"))
    }
    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
}
dependencies { implementation("androidx.webkit:webkit:1.11.0") }
