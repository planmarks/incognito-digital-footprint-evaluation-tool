Incognito shows what the internet knows about you, and helps you take it down. Everything it finds stays on your own computer.

**This is a version for testers.** Please [tell us](https://github.com/planmarks/incognito-digital-footprint-evaluation-tool/issues) what does not work. Issues are public, so leave out your name, emails, passwords and results.

## New in 0.9.2

- **Incognito for Macs**, with Intel and Apple processors, and an installer like the one for Windows.
- **Up to 1000 removal requests**, instead of 300.

## New in 0.9.1

- **Fewer false accounts:** a scan now leaves out accounts whose page says that there is none, and sites that say yes to every username. You can still see what was left out.
- **Dossier, Pages:** pages about you have their own tab, and you can mark each one Acceptable or Unwanted. Removal requests are only written for unwanted ones.
- **New Scan** is now called **Scan**, without the list of big sites to check yourself.

## Windows 10 and 11

1. Download **Incognito-Setup.exe** below.
2. Open it. If Windows says that it protected your PC, click **More info**, then **Run anyway**: we have not signed the file yet.
3. Choose **Yes** when Windows asks to allow changes, and follow the window.

[The guide for Windows](https://github.com/planmarks/incognito-digital-footprint-evaluation-tool/blob/main/docs/windows-guide.md) shows each step with pictures.

## macOS 13 or newer

1. Download **Incognito-Setup.dmg** below, open it and double-click **Incognito Setup**.
2. macOS says that it was not opened: we have not signed the file yet. Press **Done**.
3. Open **System Settings → Privacy & Security**, scroll down, press **Open Anyway**, and follow the window.

[The guide for Macs](https://github.com/planmarks/incognito-digital-footprint-evaluation-tool/blob/main/docs/mac-guide.md) shows each step with pictures.

## Ubuntu, Debian and Linux Mint

Open the terminal, paste this line and press Enter:

```bash
sudo apt install -y curl && curl -fsSL https://raw.githubusercontent.com/planmarks/incognito-digital-footprint-evaluation-tool/main/get.sh | bash
```

## Update

Do the same again. Your password, details and results stay.

## Is the file the real one?

GitHub made these files from the public code. With the [GitHub CLI](https://cli.github.com) you can check that:

```bash
gh attestation verify Incognito-Setup.exe --repo planmarks/incognito-digital-footprint-evaluation-tool
```

`SHA256SUMS.txt` has the fingerprints of the files.
