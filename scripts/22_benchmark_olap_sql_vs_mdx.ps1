# 22 - Grande etude SQL (entrepot en etoile) contre MDX (cube SSAS) sur les operations OLAP.
# Trois moteurs : "SQL" (tables en lignes, index columnstore ignore), "SQL-CS" (meme requete, index
# columnstore du script 22a disponible), "MDX" (cube MOLAP). Lancer 22a sur chaque base avant.
# 13 operations (roll-up, drill-down, slice, dice, croisement, pivot, classement, mesure calculee),
# 4 tailles (faits x1, x10, x100, x1000 ; scripts 19 et 20), mesures a chaud et a froid.
# Usage (PowerShell, sur le PC ou tournent SQL Server et SSAS) :
#   powershell -ExecutionPolicy Bypass -File C:\XP-Cube\scripts\22_benchmark_olap_sql_vs_mdx.ps1
#   options : -Echelles 1,10,100,1000 -Chaud 300 -ChaudGrand 100 -Froid 10 -Graine 20261226
#   -Suffixe a : ecrit brut_xK_a.csv, pour decouper une taille en plusieurs lancements (graines differentes) ;
#   -VerifSeule : ne fait que la verification des resultats, sans chronometrage.
# Protocole :
#   1. verification (non chronometree) : les trois moteurs doivent renvoyer les memes nombres ;
#   2. chaud : apres un tour d'echauffement, -Chaud blocs ; dans chaque bloc les 39 requetes
#      (13 operations x 3 moteurs) passent une fois, dans un ordre tire au hasard (graine fixe),
#      ce qui repartit les derives de la machine entre les moteurs ;
#   3. froid : -Froid executions par requete ; avant chacune, ClearCache XMLA cote SSAS, et
#      CHECKPOINT + DBCC DROPCLEANBUFFERS + DBCC FREEPROCCACHE cote SQL Server (droit sysadmin).
# Le temps est celui du client : envoi de la requete, execution et lecture complete du resultat.
# -ChaudGrand remplace -Chaud pour l'echelle 1000, ou une requete SQL dure plus longtemps.
# Sorties : data\benchmark_olap\brut_xK.csv (une ligne par execution), verification_xK.csv, contexte.json
param([int[]]$Echelles = @(1, 10, 100, 1000), [int]$Chaud = 300, [int]$ChaudGrand = 100, [int]$Froid = 10,
      [int]$Graine = 20261226, [string]$Sql = "localhost", [string]$Ssas = "localhost\SSASDEV",
      [string]$Cube = "XP Cube DW", [string]$Sortie = "", [string]$Suffixe = "", [switch]$VerifSeule)
$ErrorActionPreference = "Stop"
$inv = [Globalization.CultureInfo]::InvariantCulture
if (-not $Sortie) { $Sortie = Join-Path (Split-Path $PSScriptRoot) "data\benchmark_olap" }
New-Item -ItemType Directory -Force $Sortie | Out-Null
$adomd = Get-ChildItem "C:\Program Files*\*\*\*\*\Microsoft.AnalysisServices.AdomdClient.dll","C:\Windows\Microsoft.NET\assembly\GAC_MSIL\Microsoft.AnalysisServices.AdomdClient\*\*.dll" -ErrorAction SilentlyContinue | Select-Object -First 1
if (-not $adomd) { throw "AdomdClient introuvable : installer SSMS ou ADOMD.NET" }
Add-Type -Path $adomd.FullName

$def = Get-Content (Join-Path $PSScriptRoot "22_requetes_olap.json") -Raw -Encoding UTF8 | ConvertFrom-Json
$ops = @($def.operations | ForEach-Object {
  [pscustomobject]@{ op = $_.op
    sql = $_.sql.Replace("{M}", $def.sql_M).Replace("{F}", $def.sql_F)
    mdx = $_.mdx.Replace("{M0}", $def.mdx_M0).Replace("{C}", $Cube) } })
$sansCs = " OPTION (IGNORE_NONCLUSTERED_COLUMNSTORE_INDEX)"
$paires = @(foreach ($o in $ops) { foreach ($m in "SQL", "SQL-CS", "MDX") { [pscustomobject]@{ op = $o.op; moteur = $m
  texte = $(if ($m -eq "SQL") { $o.sql + $sansCs } elseif ($m -eq "SQL-CS") { $o.sql } else { $o.mdx }) } } })

function Lire-Sql($cx, $texte) {            # renvoie (nb lignes, somme des valeurs numeriques)
  $c = $cx.CreateCommand(); $c.CommandText = $texte; $c.CommandTimeout = 600
  $r = $c.ExecuteReader(); $n = 0; $s = 0.0
  while ($r.Read()) { $n++; for ($i = 0; $i -lt $r.FieldCount; $i++) { $v = $r.GetValue($i); if ($v -isnot [string] -and $v -isnot [DBNull]) { $s += [double]$v } } }
  $r.Close(); return @($n, $s)
}
function Lire-Mdx($cx, $texte) {
  $c = $cx.CreateCommand(); $c.CommandText = $texte; $c.CommandTimeout = 600
  $cs = $c.ExecuteCellSet(); $s = 0.0
  foreach ($cell in $cs.Cells) { if ($null -ne $cell.Value) { $s += [double]$cell.Value } }
  $n = $(if ($cs.Axes.Count -gt 1) { $cs.Axes[1].Positions.Count } else { 1 })
  return @($n, $s)
}
function Executer($p, $sc, $ac) { if ($p.moteur -ne "MDX") { Lire-Sql $sc $p.texte } else { Lire-Mdx $ac $p.texte } }
function Vider-Sql($sc) { $c = $sc.CreateCommand(); $c.CommandText = "CHECKPOINT; DBCC DROPCLEANBUFFERS WITH NO_INFOMSGS; DBCC FREEPROCCACHE WITH NO_INFOMSGS;"; [void]$c.ExecuteNonQuery() }
function Vider-Mdx($ac, $db) { $c = $ac.CreateCommand(); $c.CommandText = "<ClearCache xmlns=`"http://schemas.microsoft.com/analysisservices/2003/engine`"><Object><DatabaseID>$db</DatabaseID></Object></ClearCache>"; [void]$c.ExecuteNonQuery() }

$rng = New-Object Random $Graine
$verif = New-Object System.Collections.ArrayList
$debut = Get-Date
foreach ($k in $Echelles) {
  $suf = $(if ($k -eq 1) { "" } else { "_x$k" })
  $dw = "XP_Cube_DW$suf"; $db = "XP_Cube_SSAS$suf"
  $sc = New-Object Data.SqlClient.SqlConnection "Server=$Sql;Database=$dw;Integrated Security=SSPI;TrustServerCertificate=True"; $sc.Open()
  $ac = New-Object Microsoft.AnalysisServices.AdomdClient.AdomdConnection "Data Source=$Ssas;Catalog=$db"; $ac.Open()

  # 1. verification des resultats (et echauffement)
  foreach ($o in $ops) {
    $a = Lire-Sql $sc ($o.sql + $sansCs); $b = Lire-Mdx $ac $o.mdx; $a2 = Lire-Sql $sc $o.sql
    $ecart = [math]::Max([math]::Abs($a[1] - $b[1]), [math]::Abs($a[1] - $a2[1])) / [math]::Max(1.0, [math]::Abs($a[1]))
    if ($a2[0] -ne $a[0]) { throw "x$k $($o.op) : le SQL avec columnstore ne renvoie pas le meme nombre de lignes" }
    [void]$verif.Add([pscustomobject]@{ echelle = $k; op = $o.op; lignes_sql = $a[0]; lignes_mdx = $b[0]
      somme_sql = $a[1].ToString("R", $inv); somme_mdx = $b[1].ToString("R", $inv); ecart_relatif = $ecart.ToString("E2", $inv)
      identique = ($a[0] -eq $b[0] -and $ecart -lt 1e-6) })
    if ($a[0] -ne $b[0] -or $ecart -ge 1e-6) { throw "x$k $($o.op) : resultats differents entre SQL et MDX ($($a -join ' / ') contre $($b -join ' / '))" }
  }
  $verif | Where-Object { $_.echelle -eq $k } | Export-Csv (Join-Path $Sortie "verification_x$k.csv") -NoTypeInformation -Encoding UTF8
  if ($VerifSeule) { $sc.Close(); $ac.Close(); "x$k : verification seule"; continue }
  foreach ($p in $paires) { [void](Executer $p $sc $ac) }
  $nom = $(if ($Suffixe) { "brut_x${k}_$Suffixe.csv" } else { "brut_x$k.csv" })
  $w = New-Object IO.StreamWriter (Join-Path $Sortie $nom), $false, (New-Object Text.UTF8Encoding $false)
  $w.WriteLine("echelle,op,moteur,phase,rep,ordre,ms,lignes")

  # 2. chaud : blocs dans un ordre aleatoire
  $R = $(if ($k -ge 1000) { $ChaudGrand } else { $Chaud })
  $sw = New-Object Diagnostics.Stopwatch
  for ($rep = 1; $rep -le $R; $rep++) {
    $ordre = 0..($paires.Count - 1)
    for ($i = $ordre.Count - 1; $i -gt 0; $i--) { $j = $rng.Next($i + 1); $t = $ordre[$i]; $ordre[$i] = $ordre[$j]; $ordre[$j] = $t }
    $pos = 0
    foreach ($i in $ordre) {
      $p = $paires[$i]; $pos++
      $sw.Restart(); $res = Executer $p $sc $ac; $sw.Stop()
      $w.WriteLine(("{0},{1},{2},chaud,{3},{4},{5},{6}" -f $k, $p.op, $p.moteur, $rep, $pos, $sw.Elapsed.TotalMilliseconds.ToString("F4", $inv), $res[0]))
    }
  }
  # 3. froid : caches vides avant chaque execution
  for ($rep = 1; $rep -le $Froid; $rep++) {
    foreach ($p in $paires) {
      if ($p.moteur -ne "MDX") { Vider-Sql $sc } else { Vider-Mdx $ac $db }
      $sw.Restart(); $res = Executer $p $sc $ac; $sw.Stop()
      $w.WriteLine(("{0},{1},{2},froid,{3},0,{4},{5}" -f $k, $p.op, $p.moteur, $rep, $sw.Elapsed.TotalMilliseconds.ToString("F4", $inv), $res[0]))
    }
  }
  $w.Close(); $sc.Close(); $ac.Close()
  "x{0} : {1} blocs a chaud, {2} a froid, termine a {3:HH:mm:ss}" -f $k, $R, $Froid, (Get-Date)
}
if ($VerifSeule) { return }
$sc = New-Object Data.SqlClient.SqlConnection "Server=$Sql;Integrated Security=SSPI;TrustServerCertificate=True"; $sc.Open()
$c = $sc.CreateCommand(); $c.CommandText = "SELECT CAST(SERVERPROPERTY('ProductVersion') AS nvarchar(40)) + ' ' + CAST(SERVERPROPERTY('Edition') AS nvarchar(80))"; $vsql = $c.ExecuteScalar(); $sc.Close()
$ac = New-Object Microsoft.AnalysisServices.AdomdClient.AdomdConnection "Data Source=$Ssas"; $ac.Open(); $vssas = $ac.ServerVersion; $ac.Close()
$cpu = Get-CimInstance Win32_Processor | Select-Object -First 1
[ordered]@{ debut = $debut.ToString("s"); fin = (Get-Date).ToString("s"); echelles = $Echelles; blocs_chaud = $Chaud; blocs_chaud_x1000 = $ChaudGrand
  executions_froid = $Froid; graine = $Graine; operations = $ops.Count; sql_server = $vsql; ssas = $vssas
  processeur = $cpu.Name.Trim(); coeurs_logiques = $cpu.NumberOfLogicalProcessors
  memoire_go = [math]::Round((Get-CimInstance Win32_ComputerSystem).TotalPhysicalMemory / 1GB, 1) } |
  ConvertTo-Json | Set-Content (Join-Path $Sortie $(if ($Suffixe) { "contexte_x$($Echelles -join "-")_$Suffixe.json" } else { "contexte.json" })) -Encoding UTF8
"verification : $(@($verif | Where-Object identique).Count) / $($verif.Count) resultats identiques entre SQL, SQL-CS et MDX"
