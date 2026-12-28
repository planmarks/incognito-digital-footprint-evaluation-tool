# Drives system\setup.ps1 for the tests (test_windows.py) and for the pictures in docs. It is loaded inside that script, off the screen.
# What is on this computer already does not matter here: each scene says what it should find.
$win.WindowStartupLocation = 'Manual'; $win.Left = -4000; $win.Top = 0; $win.ShowActivated = $false; $win.ShowInTaskbar = $false
$scene = @{ there = $false; kept = $false; forgot = $false; trial = ''; half = $false; replaced = '' }
function There { $scene.there }
function Half { $scene.half }
function Kept { $scene.kept }
function Forgot { $scene.forgot }
function Trial($folder) { $scene.trial -and $folder -eq $scene.trial }
function Busy { $false }
function Replaced { $scene.replaced }

function Settle { $win.Dispatcher.Invoke([Action]{}, 'ApplicationIdle') }
function Press($b) { $ui[$b].RaiseEvent((New-Object Windows.RoutedEventArgs ([Windows.Controls.Primitives.ButtonBase]::ClickEvent))); Settle }
function Wait-Done { $until = (Get-Date).AddSeconds(30); while ($now.busy -and (Get-Date) -lt $until) { Settle; Start-Sleep -Milliseconds 40 } }
function Again { $now.copy = ''; $now.asked = $false; $ui.Copy.IsChecked = $false; $ui.Delete.IsChecked = $false; $ui.First.Clear(); $ui.Second.Clear(); Show 'Welcome'; Settle }
function Picture($name) {
  if (-not $Pictures) { return }
  Settle
  $c = $win.Content; $w = $c.ActualWidth + 76; $h = $c.ActualHeight + 56
  $v = New-Object Windows.Media.DrawingVisual; $dc = $v.RenderOpen()
  $dc.DrawRectangle($win.Background, $null, (New-Object Windows.Rect 0, 0, $w, $h))
  $dc.DrawRectangle((New-Object Windows.Media.VisualBrush $c), $null, (New-Object Windows.Rect 38, 30, $c.ActualWidth, $c.ActualHeight)); $dc.Close()
  $r = New-Object Windows.Media.Imaging.RenderTargetBitmap ([int]($w * 1.5)), ([int]($h * 1.5)), 144, 144, ([Windows.Media.PixelFormats]::Pbgra32); $r.Render($v)
  $e = New-Object Windows.Media.Imaging.PngBitmapEncoder; $e.Frames.Add([Windows.Media.Imaging.BitmapFrame]::Create($r))
  $f = [IO.File]::Create((Join-Path $Pictures "$name.png")); $e.Save($f); $f.Close()
}
function Tell($name) {  # one line for the test
  $texts = foreach ($p in 'WelcomeHead', 'ChooseSays', 'RemoveSays', 'DoneHead', 'Notes', 'WelcomeBad') { $ui[$p].Text }
  [Console]::Out.WriteLine((ConvertTo-Json -Compress @{ scene = $name; page = $now.page; next = "$($ui.Next.Content)"; can = $ui.Next.IsEnabled; left = "$($ui.Left.Visibility)"; bar = $ui.Bar.Value; step = $now.step; code = $now.code
    copy = "$($ui.Copy.Visibility)"; passwords = "$($ui.Passwords.Visibility)"; guide = "$($ui.Guide.Visibility)"; welcome = $texts[0]; bad = $texts[5]; choose = $texts[1]; remove = $texts[2]; done = $texts[3]; notes = $texts[4] }))
}

$win.Add_ContentRendered({
  try {
    [Console]::OutputEncoding = New-Object Text.UTF8Encoding $false
    Again; Tell 'new'; Picture 'windows-1-welcome'
    Press 'Next'; Tell 'empty'
    $ui.First.Password = 'short'; Tell 'short'
    $ui.First.Password = "p$([char]0xE4)ris-pikk ""1"" & %PATH%"; $ui.Second.Password = 'other'; Tell 'different'
    $ui.Second.Password = $ui.First.Password; Settle; Tell 'same'; Picture 'windows-2-password'
    if ($Pretend) {
      Press 'Next'; Tell 'working'
      if ($Pictures) { $until = (Get-Date).AddSeconds(15); while ($now.step -lt 2 -and (Get-Date) -lt $until) { Settle; Start-Sleep -Milliseconds 30 }; for ($i = 0; $i -lt 12; $i++) { Settle; Start-Sleep -Milliseconds 40 }; Picture 'windows-3-installing' }
      Wait-Done; Tell 'installed'; Picture 'windows-4-ready'
      Again; $scene.there = $scene.kept = $true; Again; Tell 'update'; Picture 'update'
      $env:TRIAL_FAILS = '1'; Press 'Next'; Wait-Done; Tell 'failed'; Picture 'failed'; $env:TRIAL_FAILS = ''
      Press 'Next'; Tell 'again'
      Press 'Left'; Tell 'remove'; Picture 'remove'
      $ui.Delete.IsChecked = $true; Check; Tell 'delete'; Press 'Next'; Wait-Done; Tell 'removed'; Picture 'removed'
      $scene.there = $scene.kept = $false; $scene.trial = $source; Again; Press 'Next'; Tell 'tried'; Picture 'tried'
      Press 'Next'; Wait-Done; Tell 'copied'
      $scene.trial = ''; $scene.half = $true; Again; Tell 'half'; $scene.half = $false
      $scene.replaced = 'Some Antivirus'; Again; Tell 'replaced'; Picture 'replaced'; Press 'Next'; Tell 'anyway'; $scene.replaced = ''; Again; Tell 'back'
      $scene.trial = $source; $scene.there = $scene.forgot = $true; Again; Tell 'forgot'; Press 'Next'; Tell 'new password'
    }
  } catch { [Console]::Out.WriteLine("ERROR $_ $($_.InvocationInfo.PositionMessage)"); $now.code = 9 }
  finally { $now.busy = $false; $win.Close() }
})
