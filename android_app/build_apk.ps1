# Build, align, and sign lean ConceptCast.apk v2.0.0 with bundled offline web UI (no Gradle / no internet needed)
param(
    [string]$SdkRoot = "C:\Users\Guhan\AppData\Local\Android\Sdk",
    [string]$BuildToolsVersion = "35.0.0",
    [string]$Platform = "android-35",
    [string]$JdkHome = "C:\Program Files\Android\openjdk\jdk-21.0.8"
)

$ErrorActionPreference = "Stop"
$proj = $PSScriptRoot
$repoRoot = Split-Path -Parent $proj
$frontendDir = Join-Path $repoRoot "frontend"
$bt = Join-Path $SdkRoot "build-tools\$BuildToolsVersion"
$androidJar = Join-Path $SdkRoot "platforms\$Platform\android.jar"

$aapt2 = Join-Path $bt "aapt2.exe"
$d8 = Join-Path $bt "d8.bat"
$zipalign = Join-Path $bt "zipalign.exe"
$apksigner = Join-Path $bt "apksigner.bat"
$javac = Join-Path $JdkHome "bin\javac.exe"
$keytool = Join-Path $JdkHome "bin\keytool.exe"

$env:JAVA_HOME = $JdkHome
$env:PATH = "$JdkHome\bin;$env:PATH"

$build = Join-Path $proj "build"
$dist = Join-Path $proj "dist"
if (Test-Path $build) { Remove-Item -Recurse -Force $build }
New-Item -ItemType Directory -Force -Path $build, "$build\gen", "$build\obj", "$build\dex", "$build\assets\www", $dist | Out-Null

Write-Host "[1/7] Bundling lean web UI into APK assets/www..." -ForegroundColor Cyan
Copy-Item -Path (Join-Path $frontendDir "index.html") -Destination "$build\assets\www\index.html" -Force
Copy-Item -Path (Join-Path $frontendDir "styles.css") -Destination "$build\assets\www\styles.css" -Force
Copy-Item -Path (Join-Path $frontendDir "app.js") -Destination "$build\assets\www\app.js" -Force

# Strip browser-only PWA manifest/favicon tags from the bundled APK copy of index.html
$bundledHtmlPath = "$build\assets\www\index.html"
$htmlContent = Get-Content -Path $bundledHtmlPath -Raw -Encoding UTF8
$htmlContent = [regex]::Replace($htmlContent, '\s*<link rel="(manifest|apple-touch-icon|icon)"[^>]*>\r?\n?', "`n")
Set-Content -Path $bundledHtmlPath -Value $htmlContent -Encoding UTF8 -NoNewline

Write-Host "[2/7] Compiling resources with aapt2..." -ForegroundColor Cyan
$compiledZip = Join-Path $build "res.zip"
& $aapt2 compile --dir (Join-Path $proj "res") -o $compiledZip
if ($LASTEXITCODE -ne 0) { throw "aapt2 compile failed" }

Write-Host "[3/7] Linking resources, manifest, and offline web assets..." -ForegroundColor Cyan
$unsignedApk = Join-Path $build "unsigned.apk"
& $aapt2 link -I $androidJar --manifest (Join-Path $proj "AndroidManifest.xml") --java (Join-Path $build "gen") -A "$build\assets" -o $unsignedApk $compiledZip --auto-add-overlay
if ($LASTEXITCODE -ne 0) { throw "aapt2 link failed" }

Write-Host "[4/7] Compiling Java sources..." -ForegroundColor Cyan
$javaFiles = Get-ChildItem -Recurse -Path (Join-Path $proj "src"), (Join-Path $build "gen") -Filter "*.java" | Select-Object -ExpandProperty FullName
& $javac -source 11 -target 11 -encoding UTF-8 -classpath $androidJar -d (Join-Path $build "obj") $javaFiles
if ($LASTEXITCODE -ne 0) { throw "javac failed" }

Write-Host "[5/7] Converting bytecode to DEX..." -ForegroundColor Cyan
$classFiles = Get-ChildItem -Recurse -Path (Join-Path $build "obj") -Filter "*.class" | Select-Object -ExpandProperty FullName
& $d8 --release --min-api 24 --lib $androidJar --output (Join-Path $build "dex") $classFiles
if ($LASTEXITCODE -ne 0) { throw "d8 failed" }

Write-Host "[6/7] Packaging and aligning APK..." -ForegroundColor Cyan
Add-Type -AssemblyName System.IO.Compression
Add-Type -AssemblyName System.IO.Compression.FileSystem
$zip = [System.IO.Compression.ZipFile]::Open($unsignedApk, [System.IO.Compression.ZipArchiveMode]::Update)
$dexEntry = $zip.GetEntry("classes.dex")
if ($dexEntry) { $dexEntry.Delete() }
[System.IO.Compression.ZipFileExtensions]::CreateEntryFromFile($zip, (Join-Path $build "dex\classes.dex"), "classes.dex", [System.IO.Compression.CompressionLevel]::Optimal) | Out-Null
$zip.Dispose()

$alignedApk = Join-Path $build "aligned.apk"
& $zipalign -f -p 4 $unsignedApk $alignedApk
if ($LASTEXITCODE -ne 0) { throw "zipalign failed" }

Write-Host "[7/7] Signing ConceptCast.apk..." -ForegroundColor Cyan
$keystore = Join-Path $proj "conceptcast.keystore"
if (-not (Test-Path $keystore)) {
    & $keytool -genkeypair -v -keystore $keystore -alias conceptcast -keyalg RSA -keysize 2048 -validity 10000 -storepass android -keypass android -dname "CN=Cutaway Lab Studio, O=Local, C=US" | Out-Null
    if ($LASTEXITCODE -ne 0) { throw "keytool failed" }
}

$finalApk = Join-Path $dist "ConceptCast.apk"
& $apksigner sign --ks $keystore --ks-key-alias conceptcast --ks-pass pass:android --key-pass pass:android --out $finalApk $alignedApk
if ($LASTEXITCODE -ne 0) { throw "apksigner failed" }

& $apksigner verify --verbose $finalApk
if ($LASTEXITCODE -ne 0) { throw "apksigner verify failed" }

# Clean up intermediate build files and unused v4 .idsig sidecar
if (Test-Path $build) { Remove-Item -Recurse -Force $build }
$idsig = "$finalApk.idsig"
if (Test-Path $idsig) { Remove-Item -Force $idsig }

$sizeKb = [Math]::Round((Get-Item $finalApk).Length / 1KB, 1)
Write-Host ""
Write-Host "BUILD SUCCESS: $finalApk ($sizeKb KB)" -ForegroundColor Green
