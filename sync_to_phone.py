import ftplib
import argparse
from pathlib import Path
import db_manager

# --- Feste Konfiguration für FTP-Server ---
FTP_PORT = 2221
FTP_USER = ""   # <-- Username eintragen
FTP_PASS = ""   # <-- Passwort eintragen
DEFAULT_INVOKE_DIR = ""
FTP_HOST = ""

# --- Ausschlussliste für Altlasten oder nicht gewünschte Boards ---
IGNORED_BOARDS = { "general", "Portrait", "Upscales"}

def ensure_ftp_dir(ftp, dir_path):
    try:
        ftp.cwd(dir_path)
    except ftplib.error_perm:
        parts = dir_path.split('/')
        current = ""
        for part in parts:
            if not part: continue
            current = f"{current}/{part}"
            try:
                ftp.cwd(current)
            except ftplib.error_perm:
                ftp.mkd(current)
                ftp.cwd(current)

def sync_board(ftp, invoke_dir, board_name, local_files_map):
    db_path = db_manager.get_db_path(invoke_dir)
    local_images = db_manager.get_images_in_board(db_path, board_name)
    
    # WICHTIG: Wenn das Board leer ist, direkt abbrechen,
    # damit kein unnötiger Ordner auf dem FTP-Server angelegt wird!
    if not local_images:
        print(f"📁 Board '{board_name}': Ist leer. Überspringe FTP-Ordner-Erstellung.")
        return

    # Ordnername: "ZIT_" + Board-Name
    ftp_folder_name = f"ZIT_{board_name}"
    
    # FTP-Verzeichnis sicherstellen und wechseln (erst jetzt, da Bilder da sind)
    ftp.cwd("/") # Basis
    target_path = f"/Bilder/KI_InvokeAI/{ftp_folder_name}"
    ensure_ftp_dir(ftp, target_path)
    
    # Remote Dateinamen abrufen und bereinigen (Leerzeichen/Zeilenumbrüche entfernen)
    raw_remote = []
    ftp.retrlines('NLST', raw_remote.append)
    remote_files = [f.strip().split('/')[-1] for f in raw_remote if f.strip()]
    
    print(f"📁 Board '{board_name}': Lokal {len(local_images)} Bilder | Auf FTP-Server {len(remote_files)} Dateien")

    # UPLOAD-LOGIK mit der übergebenen Map
    count_found = 0
    for img_name in local_images:
        if img_name not in remote_files:
            local_path = local_files_map.get(img_name)
            
            if local_path and local_path.is_file():
                print(f"⬆️ Lade hoch: {img_name}")
                with open(local_path, 'rb') as f:
                    ftp.storbinary(f"STOR {img_name}", f)
                count_found += 1
            else:
                print(f"⚠️ Bild {img_name} in DB gefunden, aber lokal nicht in der Index-Map!")
                
    print(f"✅ Board '{board_name}': {count_found} neue Dateien hochgeladen.")

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--invoke-dir", required=False, default=DEFAULT_INVOKE_DIR, help="Pfad zum InvokeAI Verzeichnis")
    parser.add_argument("--boards", nargs="+", help="Boards zum Syncen, sonst alle")
    parser.add_argument("--host", default=FTP_HOST, help=f"FTP-IP-Adresse des Smartphones (Standard: {FTP_HOST})")
    args = parser.parse_args()

    print(f"🔒 Verbinde per FTPS mit {FTP_HOST}:{FTP_PORT}...")
    try:
        ftp = ftplib.FTP_TLS()
        ftp.connect(args.host, FTP_PORT, timeout=5) # 5 Sekunden Timeout, damit es nicht endlos hängt
        ftp.login(FTP_USER, FTP_PASS)
        # Wichtig für FTPS: Datenkanal absichern
        ftp.prot_p()
    except (OSError, ftplib.error_perm) as e:
        print(f"\n❌ Fehler: Konnte keine Verbindung zum Smartphone unter '{args.host}:{FTP_PORT}' herstellen.")
        print(f"   Details: {e}")
        print("   Tipp: Überprüfe, ob die FTP-App auf dem Smartphone läuft und ob sich die IP-Adresse geändert hat.")
        return

    db_path = db_manager.get_db_path(args.invoke_dir)
    boards = args.boards or db_manager.get_boards(db_path)
    invoke_root = Path(args.invoke_dir)
    print(f"🔍 Indexiere lokale Dateien unter {invoke_root} ...")
    local_files_map = {f.name: f for f in invoke_root.rglob("*.png")}
    print(f"✅ {len(local_files_map)} Bilder gefunden.")
    
    for board in boards:
        if board in IGNORED_BOARDS:
            print(f"\n⏩ Überspringe Board (Ausschlussliste): {board}")
            continue
            
        print(f"\n🔄 Syncing Board: {board}")
        sync_board(ftp, args.invoke_dir, board, local_files_map)
    
    ftp.quit()
    print("\n✅ Sync abgeschlossen.")

if __name__ == "__main__":
    main()
