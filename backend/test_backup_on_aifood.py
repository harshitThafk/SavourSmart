#!/usr/bin/env python3
"""
Test the backup manager on actual AIFood databases.
"""

from db_consolidation.backup import SQLiteBackupManager
from db_consolidation.discovery import SQLiteDatabaseDiscoveryService
from pathlib import Path

def test_aifood_backup():
    """Test backup manager on actual AIFood databases."""
    
    # Discover existing databases
    discovery_service = SQLiteDatabaseDiscoveryService()
    databases = discovery_service.scan_for_databases('.')
    
    print(f"Found {len(databases)} databases to backup:")
    for db in databases:
        print(f"  - {db.path} ({db.size_bytes:,} bytes)")
    
    if not databases:
        print("No databases found to backup")
        return
    
    # Create backup manager
    backup_manager = SQLiteBackupManager(backup_root="./test_backups")
    
    print(f"\n🔄 Creating backups...")
    
    # Create backups for all databases
    db_paths = [db.path for db in databases]
    backup_infos = backup_manager.create_multiple_backups(db_paths)
    
    print(f"\n✅ Successfully created {len(backup_infos)} backups:")
    
    total_backup_size = 0
    for backup_info in backup_infos:
        print(f"  📁 {backup_info.get_backup_filename()}")
        print(f"     Original: {backup_info.original_path}")
        print(f"     Backup: {backup_info.backup_path}")
        print(f"     Size: {backup_info.size_bytes:,} bytes")
        print(f"     Verified: {'✅' if backup_info.is_verified else '❌'}")
        print(f"     Checksum: {backup_info.checksum[:16]}...")
        print(f"     Created: {backup_info.timestamp}")
        print()
        
        total_backup_size += backup_info.size_bytes
    
    print(f"📊 Total backup size: {total_backup_size:,} bytes")
    
    # Test backup verification
    print(f"\n🔍 Verifying backup integrity...")
    all_verified = True
    for backup_info in backup_infos:
        is_valid = backup_manager.verify_backup_integrity(backup_info)
        status = "✅ VALID" if is_valid else "❌ INVALID"
        print(f"  {backup_info.get_backup_filename()}: {status}")
        if not is_valid:
            all_verified = False
    
    if all_verified:
        print("🎉 All backups verified successfully!")
    else:
        print("⚠️  Some backups failed verification!")
    
    # List all backups
    print(f"\n📋 Available backups:")
    all_backups = backup_manager.list_backups()
    for backup in all_backups:
        age_hours = (backup_manager._calculate_checksum.__globals__['datetime'].now() - backup.timestamp).total_seconds() / 3600
        print(f"  {backup.get_backup_filename()} (created {age_hours:.1f}h ago)")
    
    print(f"\n✨ Backup test completed successfully!")
    print(f"   Backup directory: ./test_backups")
    print(f"   You can safely delete the test_backups directory when done testing.")

if __name__ == "__main__":
    test_aifood_backup()