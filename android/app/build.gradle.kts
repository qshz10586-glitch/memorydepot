plugins {
    id("com.android.application")
    id("com.chaquo.python")
}

android {
    namespace = "com.memorydepot.converter"
    compileSdk = 35

    defaultConfig {
        applicationId = "com.memorydepot.converter"
        minSdk = 24
        targetSdk = 35
        versionCode = 4
        versionName = "0.0.1"

        ndk {
            // -PonlyArm64=true 时只打 arm64，用于在带 ARM 翻译的 x86_64 模拟器上验证 arm64 运行时。
            abiFilters += if ((findProperty("onlyArm64") as String?) == "true") {
                listOf("arm64-v8a")
            } else {
                listOf("arm64-v8a", "x86_64")
            }
        }
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }

    signingConfigs {
        create("release") {
            // 密钥库和口令不入库：口令文件默认放在用户目录 ~/.memorydepot/keystore.properties，
            // 也可以用 MD_KEYSTORE_PROPS 指定路径，或用环境变量 MD_STORE_PASSWORD / MD_KEY_PASSWORD 提供。
            val propsFile = System.getenv("MD_KEYSTORE_PROPS")?.takeIf { it.isNotBlank() }
                ?.let { file(it) }
                ?: file(System.getProperty("user.home") + "/.memorydepot/keystore.properties")
            fun localProp(key: String): String {
                if (!propsFile.exists()) return ""
                return propsFile.readLines()
                    .firstOrNull { it.trimStart().startsWith("$key=") }
                    ?.substringAfter("=")?.trim() ?: ""
            }
            fun setting(key: String, env: String, fallback: String = ""): String {
                val local = localProp(key)
                if (local.isNotEmpty()) return local
                val fromEnv = System.getenv(env)
                if (!fromEnv.isNullOrEmpty()) return fromEnv
                return fallback
            }
            val storeName = localProp("storeFile").ifEmpty { "memorydepot-release.jks" }
            val store = file("../keystore/$storeName")
            if (store.exists()) {
                storeFile = store
                storePassword = setting("storePassword", "MD_STORE_PASSWORD")
                keyAlias = setting("keyAlias", "MD_KEY_ALIAS", "memorydepot")
                keyPassword = setting("keyPassword", "MD_KEY_PASSWORD")
            }
        }
    }

    buildTypes {
        getByName("release") {
            signingConfig = signingConfigs.getByName("release")
            isMinifyEnabled = false
        }
    }
}

chaquopy {
    defaultConfig {
        // 与本机打包用的 Python 版本一致，避免 pyc 编译版本不匹配。
        version = "3.14"
        // 用环境变量 MD_BUILD_PYTHON 或 -PmdBuildPython=... 指定 Python 路径；
        // 默认走 PATH 里的 python，方便换机器/CI 构建。
        val buildPythonPath = System.getenv("MD_BUILD_PYTHON")?.takeIf { it.isNotBlank() }
            ?: (findProperty("mdBuildPython") as String?)?.takeIf { it.isNotBlank() }
            ?: "python"
        buildPython(buildPythonPath)
    }
}
