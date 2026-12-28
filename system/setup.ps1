# The window that installs, updates and removes Incognito on Windows. It asks everything first and then lets system\install.ps1 work.
#   -Pictures <folder>   for the guide and the tests: saves a picture of each page there. Nothing is installed
#   -Pretend <script>    for the tests: runs this script in place of system\install.ps1, and presses the buttons itself
param([ValidateSet('install', 'uninstall')][string]$What = 'install', [ValidatePattern('^(S-1-[\d-]+)?$')][string]$Person = '', [string]$Pictures = '', [string]$Pretend = '')
$ErrorActionPreference = 'Stop'
$me = [Security.Principal.WindowsIdentity]::GetCurrent()
if (-not $Person) { $Person = $me.User.Value }  # who installs it: an administrator may type their password for somebody else
$powershell = "$env:SystemRoot\System32\WindowsPowerShell\v1.0\powershell.exe"
$admin = ([Security.Principal.WindowsPrincipal]$me).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
$trial = [bool]($Pictures -or $Pretend)
if ($trial -and $Pretend -and $admin) { throw 'Not as administrator.' }

if (-not $admin -and -not $trial) {
  try {
    Start-Process -Verb RunAs -WindowStyle Hidden -FilePath $powershell -ArgumentList "-NoProfile -STA -ExecutionPolicy Bypass -File `"$PSCommandPath`" $What $Person"
    exit 0
  } catch {
    Write-Host "`n  Nothing was changed. Incognito needs your Yes once, to set up its services and the walls around your details.`n  Open the installer again to try again.`n"
    exit 1
  }
}

Add-Type -AssemblyName PresentationFramework, PresentationCore, WindowsBase, System.Windows.Forms
$D = Join-Path $env:ProgramFiles 'Incognito'
$S = Join-Path $env:ProgramData 'Incognito'
$source = Split-Path $PSScriptRoot
$PAGE = 'http://localhost:8091/'
$VERSION = [regex]::Match([IO.File]::ReadAllText((Join-Path $source 'app\version.py')), 'VERSION = "([\d.]+)"').Groups[1].Value

[xml]$xaml = @'
<Window xmlns="http://schemas.microsoft.com/winfx/2006/xaml/presentation" xmlns:x="http://schemas.microsoft.com/winfx/2006/xaml" Title="Incognito" Width="660" Height="560"
        ResizeMode="CanMinimize" WindowStartupLocation="CenterScreen" Background="#111111" Foreground="#F2F2F2" FontFamily="Segoe UI" FontSize="15" UseLayoutRounding="True" TextOptions.TextFormattingMode="Display">
  <Window.Resources>
    <Style TargetType="TextBlock"><Setter Property="TextWrapping" Value="Wrap"/><Setter Property="LineHeight" Value="22"/></Style>
    <Style x:Key="Head" TargetType="TextBlock"><Setter Property="FontSize" Value="25"/><Setter Property="FontWeight" Value="SemiBold"/><Setter Property="TextWrapping" Value="Wrap"/><Setter Property="Margin" Value="0,0,0,12"/></Style>
    <Style x:Key="Soft" TargetType="TextBlock"><Setter Property="Foreground" Value="#B0B0B0"/><Setter Property="TextWrapping" Value="Wrap"/><Setter Property="LineHeight" Value="21"/><Setter Property="FontSize" Value="14"/></Style>
    <Style TargetType="Button">
      <Setter Property="Foreground" Value="#F2F2F2"/><Setter Property="Background" Value="#262626"/><Setter Property="BorderBrush" Value="#4A4A4A"/><Setter Property="Padding" Value="22,9"/><Setter Property="Margin" Value="10,0,0,0"/><Setter Property="Cursor" Value="Hand"/>
      <Setter Property="Template"><Setter.Value><ControlTemplate TargetType="Button">
        <Border x:Name="b" CornerRadius="18" Background="{TemplateBinding Background}" BorderBrush="{TemplateBinding BorderBrush}" BorderThickness="1" Padding="{TemplateBinding Padding}"><ContentPresenter HorizontalAlignment="Center" VerticalAlignment="Center"/></Border>
        <ControlTemplate.Triggers>
          <Trigger Property="IsMouseOver" Value="True"><Setter TargetName="b" Property="BorderBrush" Value="#9A9A9A"/></Trigger>
          <Trigger Property="IsKeyboardFocused" Value="True"><Setter TargetName="b" Property="BorderBrush" Value="#FFFFFF"/><Setter TargetName="b" Property="BorderThickness" Value="2"/></Trigger>
          <Trigger Property="IsEnabled" Value="False"><Setter Property="Opacity" Value="0.4"/></Trigger>
        </ControlTemplate.Triggers></ControlTemplate></Setter.Value></Setter>
    </Style>
    <Style x:Key="Main" TargetType="Button" BasedOn="{StaticResource {x:Type Button}}"><Setter Property="Background" Value="#3565D4"/><Setter Property="BorderBrush" Value="#5B86E8"/><Setter Property="FontWeight" Value="SemiBold"/></Style>
    <Style TargetType="PasswordBox"><Setter Property="Background" Value="#1C1C1C"/><Setter Property="Foreground" Value="#F2F2F2"/><Setter Property="CaretBrush" Value="#F2F2F2"/><Setter Property="BorderBrush" Value="#5A5A5A"/><Setter Property="Padding" Value="9,7"/><Setter Property="Margin" Value="0,5,0,13"/><Setter Property="MaxLength" Value="500"/></Style>
    <Style TargetType="CheckBox"><Setter Property="Foreground" Value="#F2F2F2"/><Setter Property="VerticalContentAlignment" Value="Center"/></Style>
  </Window.Resources>
  <Grid Margin="38,30,38,26">
    <Grid.RowDefinitions><RowDefinition Height="Auto"/><RowDefinition Height="*"/><RowDefinition Height="Auto"/></Grid.RowDefinitions>
    <StackPanel Orientation="Horizontal" Margin="0,0,0,22"><Image x:Name="Logo" Width="38" Height="38" RenderOptions.BitmapScalingMode="HighQuality"/><TextBlock Text="Incognito" FontSize="20" FontWeight="SemiBold" Margin="13,7,0,0"/></StackPanel>

    <StackPanel x:Name="Welcome" Grid.Row="1">
      <TextBlock x:Name="WelcomeHead" Style="{StaticResource Head}"/>
      <TextBlock x:Name="WelcomeText"/>
      <StackPanel x:Name="WelcomeSteps" Margin="0,18,0,0">
        <TextBlock Margin="0,0,0,9"><Run Foreground="#7EA2F5" FontWeight="SemiBold">1</Run>&#x2002; You choose a password</TextBlock>
        <TextBlock Margin="0,0,0,9"><Run Foreground="#7EA2F5" FontWeight="SemiBold">2</Run>&#x2002; Incognito installs itself. It takes about 5 minutes and needs the internet</TextBlock>
        <TextBlock Margin="0,0,0,9"><Run Foreground="#7EA2F5" FontWeight="SemiBold">3</Run>&#x2002; Incognito opens in your browser</TextBlock>
      </StackPanel>
      <TextBlock x:Name="WelcomeSoft" Style="{StaticResource Soft}" Margin="0,16,0,0"/>
      <TextBlock x:Name="WelcomeBad" Foreground="#FF8A80" Margin="0,16,0,0"/>
    </StackPanel>

    <StackPanel x:Name="Choose" Grid.Row="1" Visibility="Collapsed">
      <TextBlock Style="{StaticResource Head}" Text="Your password"/>
      <TextBlock Text="You type it each time you open Incognito, so nobody else at this computer can see your results. Keep it somewhere safe."/>
      <CheckBox x:Name="Copy" Margin="0,16,0,0"><TextBlock x:Name="CopyText"/></CheckBox>
      <StackPanel x:Name="Passwords" Margin="0,18,0,0">
        <Label Content="_Password, 10 or more characters" Foreground="#F2F2F2" Padding="0" Target="{Binding ElementName=First}"/><PasswordBox x:Name="First"/>
        <Label Content="The same password _again" Foreground="#F2F2F2" Padding="0" Target="{Binding ElementName=Second}"/><PasswordBox x:Name="Second"/>
      </StackPanel>
      <TextBlock x:Name="ChooseSays" Style="{StaticResource Soft}"/>
      <TextBlock x:Name="OtherLine" Margin="0,12,0,0" FontSize="14"><Hyperlink x:Name="Other" Foreground="#8FB0FF">I tried Incognito before, in another folder</Hyperlink></TextBlock>
    </StackPanel>

    <StackPanel x:Name="Remove" Grid.Row="1" Visibility="Collapsed">
      <TextBlock Style="{StaticResource Head}" Text="Remove Incognito?"/>
      <TextBlock Text="The program, its services and its firewall rules are removed from this computer."/>
      <CheckBox x:Name="Delete" Margin="0,20,0,0"><TextBlock Text="Also delete my details, results and password vault"/></CheckBox>
      <TextBlock x:Name="RemoveSays" Style="{StaticResource Soft}" Margin="26,6,0,0"/>
    </StackPanel>

    <StackPanel x:Name="Work" Grid.Row="1" Visibility="Collapsed">
      <TextBlock x:Name="WorkHead" Style="{StaticResource Head}"/>
      <TextBlock x:Name="WorkText" Style="{StaticResource Soft}"/>
      <ProgressBar x:Name="Bar" Height="8" Margin="0,18,0,16" Minimum="0" Maximum="100" Background="#2A2A2A" Foreground="#4A7BEA" BorderThickness="0"/>
      <StackPanel x:Name="Steps"/>
    </StackPanel>

    <ScrollViewer x:Name="Done" Grid.Row="1" Visibility="Collapsed" VerticalScrollBarVisibility="Auto"><StackPanel>
      <TextBlock x:Name="DoneHead" Style="{StaticResource Head}"/>
      <TextBlock x:Name="DoneText"/>
      <StackPanel x:Name="Guide" Margin="0,16,0,0">
        <TextBlock Margin="0,0,0,10"><Run FontWeight="SemiBold">Open it:</Run> click Start, type Incognito and press Enter.</TextBlock>
        <TextBlock Margin="0,0,0,10"><Run FontWeight="SemiBold">First time:</Run> write your name and email in Settings, then press New Scan.</TextBlock>
        <TextBlock Margin="0,0,0,10"><Run FontWeight="SemiBold">Shut it down:</Run> press the power button at the top of Incognito, or choose &#8220;Shut down Incognito&#8221; in the Start menu.</TextBlock>
        <TextBlock Margin="0,0,0,10"><Run FontWeight="SemiBold">Update or remove it:</Run> open Incognito-Setup again.</TextBlock>
      </StackPanel>
      <TextBox x:Name="Notes" Margin="0,14,0,0" Visibility="Collapsed" IsReadOnly="True" TextWrapping="Wrap" MaxHeight="190" VerticalScrollBarVisibility="Auto" Background="#1C1C1C" Foreground="#D8D8D8" BorderBrush="#4A4A4A" Padding="10" FontSize="13"/>
    </StackPanel></ScrollViewer>

    <DockPanel Grid.Row="2" LastChildFill="False" Margin="0,16,0,0">
      <Button x:Name="Left" DockPanel.Dock="Left" Margin="0"/>
      <Button x:Name="Next" DockPanel.Dock="Right" Style="{StaticResource Main}" IsDefault="True"/>
      <Button x:Name="Cancel" DockPanel.Dock="Right" IsCancel="True"/>
    </DockPanel>
  </Grid>
</Window>
'@
$win = [Windows.Markup.XamlReader]::Load((New-Object Xml.XmlNodeReader $xaml))
$ui = @{}
$xaml.SelectNodes('//*') | ForEach-Object { $n = $_.GetAttribute('Name', 'http://schemas.microsoft.com/winfx/2006/xaml'); if ($n) { $ui[$n] = $win.FindName($n) } }
$icons = [Windows.Media.Imaging.BitmapDecoder]::Create((New-Object Uri (Join-Path $PSScriptRoot 'incognito.ico')), 'None', 'OnLoad').Frames  # OnLoad: the file can be deleted meanwhile
$ui.Logo.Source = $icons | Sort-Object PixelWidth | Select-Object -Last 1; $win.Icon = $ui.Logo.Source

$STEPS = @{ install = 'Getting ready', 'Installing the program', 'Creating the services', 'Making the folders for your details', 'Checking the walls around your details', 'Installing the scan tools', 'Starting Incognito'
            uninstall = 'Turning Incognito off', 'Removing the program', 'Deleting your details' }
$SHARE = @{ install = 0, 10, 22, 26, 30, 38, 92; uninstall = 0, 25, 85 }  # where on the bar each step begins
$now = @{ page = ''; what = $What; copy = ''; asked = $false; process = $null; out = $null; err = $null; notes = @(); why = ''; step = 0; busy = $false; code = 0; other = '' }

function There {  # it is in the list of installed programs, and not only half
  $k = Get-Item 'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\Incognito' -ErrorAction SilentlyContinue
  [bool]$k -and -not $k.GetValue('Unfinished')
}
function Half { (Test-Path (Join-Path $D 'python')) -and -not (There) }  # an installation that broke off
function Kept { Test-Path (Join-Path $S 'data\auth.json') }  # details and password from before
function Forgot { (Test-Path (Join-Path $S 'data\me')) -and -not (Kept) }  # only the password was deleted, so a new one can be chosen
function Trial($folder) { foreach ($f in $folder, (Join-Path $folder 'data')) { if (Test-Path -LiteralPath (Join-Path $f 'auth.json')) { return $true } }; $false }

function Replaced {  # programs that took over from the Windows firewall, which is the wall around your details. Windows itself still says that its firewall is on
  try { @(@((New-Object -ComObject HNetCfg.FwProducts) | Where-Object { $_.RuleCategories -contains 2 } | ForEach-Object { $_.DisplayName }) | Select-Object -Unique) -join ', ' } catch { '' }
}
function Warn {
  $now.other = Replaced
  $ui.WelcomeBad.Text = if ($now.other) { "Another program has taken over from the Windows firewall, which Incognito needs to keep your details off the internet: $($now.other). Turn off its firewall first (its virus protection can stay on). Otherwise the installation will probably stop." } else { '' }
}

function Show($page) {
  $now.page = $page
  foreach ($p in 'Welcome', 'Choose', 'Remove', 'Work', 'Done') { $ui[$p].Visibility = if ($p -eq $page) { 'Visible' } else { 'Collapsed' } }
  $ui.Left.Visibility = $ui.Next.Visibility = $ui.Cancel.Visibility = 'Visible'
  $ui.Next.IsEnabled = $true; $ui.Cancel.Content = 'Cancel'; $ui.Left.Content = 'Back'
  switch ($page) {
    'Welcome' {
      Warn
      if (There) {
        $ui.WelcomeHead.Text = 'Update Incognito'; $ui.WelcomeText.Text = "Incognito is already on this computer. Update brings it to version $VERSION. Your password, details and results stay."
        if (Forgot) { $ui.WelcomeText.Text = 'Your details are still here, but there is no password. Choose a new one on the next page.' }
        $ui.WelcomeSteps.Visibility = 'Collapsed'; $ui.WelcomeSoft.Text = 'It takes a few minutes and needs the internet. A scan that is running is cut off.'
        $ui.Next.Content = if (Forgot) { 'Next' } else { 'Update' }; $ui.Left.Content = [string]'Remove' + [char]0x2026
      } else {
        $ui.WelcomeHead.Text = 'Welcome'; $ui.WelcomeText.Text = 'Incognito finds what the internet knows about you and helps you take it down. Everything it finds stays on this computer.'
        $ui.WelcomeSoft.Text = if (Kept) { 'Your details from an earlier installation are still here. Incognito uses them again, with the password you had.' } else { 'It starts together with Windows and runs quietly in the background. You can shut it down or remove it at any time.' }
        $ui.WelcomeSteps.Visibility = if (Kept) { 'Collapsed' } else { 'Visible' }
        $ui.Next.Content = if (Kept) { 'Install' } else { 'Next' }; if (Half) { $ui.Left.Content = [string]'Remove' + [char]0x2026 } else { $ui.Left.Visibility = 'Collapsed' }
      }
      $null = $ui.Next.Focus()
    }
    'Choose' {
      $ui.OtherLine.Visibility = if (Forgot) { 'Collapsed' } else { 'Visible' }
      if (-not (Forgot) -and -not $now.copy -and (Trial $source) -and -not $now.asked) { $now.asked = $true; $now.copy = $source; $ui.Copy.IsChecked = $true }
      $ui.Next.Content = 'Install'
      Check
      if (-not $ui.Copy.IsChecked) { $null = $ui.First.Focus() }
    }
    'Remove' { if ($What -eq 'uninstall') { $ui.Left.Visibility = 'Collapsed' }; Check }
    'Work' {
      $ui.Left.Visibility = $ui.Next.Visibility = $ui.Cancel.Visibility = 'Collapsed'
      $ui.WorkHead.Text = if ($now.what -eq 'install') { 'Installing Incognito' } else { 'Removing Incognito' }
      $ui.WorkText.Text = if ($now.what -eq 'install') { 'You can do other things meanwhile. Leave this window open and the computer on.' } else { 'This takes a moment.' }
      $ui.Steps.Children.Clear(); $now.step = 0; $ui.Bar.Value = 0
      $names = $STEPS[$now.what]; if ($now.what -eq 'uninstall' -and -not $ui.Delete.IsChecked) { $names = $names[0..1] }
      foreach ($n in $names) { $t = New-Object Windows.Controls.TextBlock; $t.Tag = $n; $t.Margin = '0,0,0,9'; $null = $ui.Steps.Children.Add($t) }
      Mark 1
    }
  }
}

function Mark($step, $more = '') {  # which step it is at: done ones get a tick
  $now.step = $step; $i = 0
  foreach ($t in $ui.Steps.Children) {
    $i++
    $t.Text = $(if ($i -lt $step) { [string][char]0x2713 } elseif ($i -eq $step) { [string][char]0x25CF } else { [string][char]0x25CB }) + [char]0x2002 + ' ' + $t.Tag + $(if ($i -eq $step) { $more })
    $t.Foreground = if ($i -lt $step) { '#8FD19E' } elseif ($i -eq $step) { '#FFFFFF' } else { '#8A8A8A' }
  }
  if ($step -le $SHARE[$now.what].Count) { $ui.Bar.Value = [Math]::Max($ui.Bar.Value, $SHARE[$now.what][$step - 1] + 2) }
}

function Check {  # may the button be pressed, and if not, why
  if ($now.page -eq 'Remove') {
    $ui.RemoveSays.Text = if ($ui.Delete.IsChecked) { 'This cannot be undone. Nobody can bring them back, not even we.' } else { 'They stay on this computer, for when you install Incognito again.' }
    $ui.Next.Content = if ($ui.Delete.IsChecked) { 'Remove and delete' } else { 'Remove' }
    return
  }
  if ($now.page -ne 'Choose') { return }
  $ui.Copy.Visibility = if ($now.copy) { 'Visible' } else { 'Collapsed' }
  $ui.CopyText.Text = 'Take over my details and password from the version I tried before, in ' + $now.copy
  $use = $now.copy -and $ui.Copy.IsChecked
  $ui.Passwords.Visibility = if ($use) { 'Collapsed' } else { 'Visible' }
  $a = $ui.First.Password; $b = $ui.Second.Password
  $ui.ChooseSays.Text = if ($use) { 'Then you use the password you had there.' } elseif ($a.Length -eq 0) { 'A short sentence is easy to remember and hard to guess.' } elseif ($a.Length -lt 10) { "$(10 - $a.Length) more characters are needed." } elseif ($b.Length -eq 0) { 'Good. Now type it again.' } elseif ($a -cne $b) { 'The two passwords are not the same.' } else { 'Good. Both are the same.' }
  $ui.Next.IsEnabled = $use -or ($a.Length -ge 10 -and $a -ceq $b)
}

function Busy {  # the version that was tried without installing holds the same places
  if ((There) -or (Half)) { return $false }
  $c = New-Object Net.Sockets.TcpClient
  try { return $c.ConnectAsync('127.0.0.1', 8091).Wait(600) -and $c.Connected } catch { return $false } finally { $c.Close() }
}

function Quote($t) { '"' + $t + '"' }

function Start-Work($what) {
  $now.what = $what; $now.notes = @(); $now.why = ''
  $said = @{}
  if ($what -eq 'uninstall') { $said.delete = [bool]$ui.Delete.IsChecked }
  elseif (-not (Kept)) { if ($now.copy -and $ui.Copy.IsChecked) { $said.copy = $now.copy } else { $said.password = $ui.First.Password } }
  Show 'Work'
  $i = New-Object Diagnostics.ProcessStartInfo $powershell
  $i.Arguments = '-NoProfile -NonInteractive -ExecutionPolicy Bypass -File ' + (Quote $(if ($Pretend) { $Pretend } else { Join-Path $PSScriptRoot 'install.ps1' })) + " $what $Person"
  $i.UseShellExecute = $false; $i.CreateNoWindow = $true; $i.RedirectStandardOutput = $true; $i.RedirectStandardError = $true; $i.StandardOutputEncoding = $i.StandardErrorEncoding = [Text.Encoding]::UTF8
  $i.WorkingDirectory = "$env:SystemRoot\System32"  # not in a folder that has to go
  $i.EnvironmentVariables['INCOGNITO_ANSWERS'] = ConvertTo-Json $said -Compress
  $now.process = [Diagnostics.Process]::Start($i)
  $ui.First.Clear(); $ui.Second.Clear()
  $now.out = $now.process.StandardOutput.ReadLineAsync(); $now.err = $now.process.StandardError.ReadToEndAsync()
  $now.busy = $true; $timer.Start()
}

function Heard($line) {
  if ($line -match '^(\d)\. ') { Mark ([int]$Matches[1]) }
  elseif ($line -match '^\s+Tool (\d+) of (\d+)') { Mark $now.step ": $($Matches[1]) of $($Matches[2])"; $ui.Bar.Value = [Math]::Max($ui.Bar.Value, 38 + 50 * [int]$Matches[1] / [int]$Matches[2]) }
  elseif ($line -match '^It did not work: (.*)') { $now.why = $Matches[1] }
  elseif ($now.why) { $now.why += "`n" + $line.Trim() }
  elseif ($line -match '^\s+Note: (.*)') { $now.notes += $Matches[1] }
  elseif ($now.notes.Count -and $line -match '^   \S') { $now.notes[-1] += "`n" + $line.Trim() }
}

function Finish($code) {
  $timer.Stop(); $now.busy = $false
  Show 'Done'
  $ui.Left.Visibility = 'Collapsed'; $ui.Cancel.Content = 'Close'; $ui.Guide.Visibility = 'Collapsed'; $ui.Notes.Visibility = 'Collapsed'
  if ($code -ne 0) {
    $ui.DoneHead.Text = if ($now.what -eq 'install') { 'Incognito was not installed' } else { 'Incognito was not removed' }
    $ui.DoneText.Text = 'Your details are untouched. You can try again. If it happens again, add this text when you ask for help:'
    $why = $now.why; if (-not $why) { $why = $now.err.Result.Trim() }; if (-not $why) { $why = "It ended with the number $code." }
    $ui.Notes.Text = (@($why) + $now.notes) -join "`n`n"; $ui.Notes.Visibility = 'Visible'
    $ui.Left.Content = 'Copy the text'; $ui.Left.Visibility = 'Visible'; $ui.Next.Content = 'Try again'
  } elseif ($now.what -eq 'install') {
    $ui.DoneHead.Text = 'Incognito is ready'; $ui.DoneText.Text = 'It runs now, and starts together with Windows from here on.'
    $ui.Guide.Visibility = 'Visible'; $ui.Next.Content = 'Open Incognito'
  } else {
    $ui.DoneHead.Text = 'Incognito is removed'; $ui.DoneText.Text = if ($ui.Delete.IsChecked) { 'Your details are deleted too.' } else { "Your details are still in $S, for when you install Incognito again." }
    $ui.Next.Visibility = 'Collapsed'
  }
  if ($code -eq 0 -and $now.notes.Count) { $ui.Notes.Text = "Good to know:`n" + $now.notes -join "`n`n"; $ui.Notes.Visibility = 'Visible' }
  $now.code = $code; $win.Activate() | Out-Null
}

$timer = New-Object Windows.Threading.DispatcherTimer
$timer.Interval = [TimeSpan]::FromMilliseconds(150)
$timer.Add_Tick({
  try {
    while ($now.out.IsCompleted) {
      if ($null -eq $now.out.Result) { if ($now.process.HasExited) { Finish $now.process.ExitCode }; return }
      Heard $now.out.Result
      $now.out = $now.process.StandardOutput.ReadLineAsync()
    }
  } catch { $now.why = "$_"; Finish 1 }
})

$ui.Next.Add_Click({
  switch ($now.page) {
    'Welcome' {
      if (Busy) { $ui.WelcomeBad.Text = 'The version you tried without installing is still open, or another program uses its place. Close its window, then press the button again.'; return }
      if (Kept) { Start-Work 'install' } else { Show 'Choose' }
    }
    'Choose' { Start-Work 'install' }
    'Remove' { Start-Work 'uninstall' }
    'Done' {
      if ($now.code) { if ($now.what -eq 'install') { Show 'Welcome' } else { Show 'Remove' }; return }
      if (-not $trial) { Start-Process "$env:SystemRoot\explorer.exe" $PAGE }  # explorer.exe: your browser opens with your rights, not those of an administrator
      $win.Close()
    }
  }
})
$ui.Left.Add_Click({
  if ($now.page -eq 'Welcome') { Show 'Remove' } elseif ($now.page -eq 'Done') { [Windows.Clipboard]::SetText($ui.Notes.Text); $ui.Left.Content = 'Copied' } else { Show 'Welcome' }
})
$win.Add_Activated({ if ($now.page -eq 'Welcome' -and $now.other) { Warn } })  # you come back after turning it off
$ui.Cancel.Add_Click({ $win.Close() })
$ui.First.Add_PasswordChanged({ Check }); $ui.Second.Add_PasswordChanged({ Check })
foreach ($b in $ui.Copy, $ui.Delete) { $b.Add_Click({ Check }) }
$ui.Other.Add_Click({
  $f = New-Object Windows.Forms.FolderBrowserDialog; $f.Description = 'Choose the Incognito folder you used before. It has start.py in it.'; $f.ShowNewFolderButton = $false
  if ($f.ShowDialog() -ne 'OK') { return }
  if (Trial $f.SelectedPath) { $now.copy = $f.SelectedPath; $ui.Copy.IsChecked = $true; Check } else { $ui.ChooseSays.Text = 'There are no details of Incognito in that folder.' }
})
$win.Add_Closing({ if ($now.busy) { $_.Cancel = $true; $ui.WorkText.Text = 'Please wait until it is done. Stopping now would leave Incognito half installed.' } })
$win.Dispatcher.Add_UnhandledException({ $_.Handled = $true; [Windows.MessageBox]::Show("$($_.Exception.Message)", 'Incognito') | Out-Null })

if ($trial) { . (Join-Path $source 'tests\setup_window.ps1') }
if (-not [Environment]::Is64BitOperatingSystem -or [Environment]::OSVersion.Version.Build -lt 17763) {
  Show 'Welcome'; $ui.WelcomeBad.Text = 'Incognito needs a 64-bit Windows 10 (version 1809 or newer) or Windows 11.'; $ui.Next.Visibility = 'Collapsed'
} else { Show $(if ($What -eq 'uninstall') { 'Remove' } else { 'Welcome' }) }
$null = $win.ShowDialog()
if ($now.code) { exit 1 }
