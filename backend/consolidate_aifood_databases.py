#!/usr/bin/env python3
"""
AIFood Database Consolidation Script

This script consolidates the AIFood application's multiple databases into a single
unified database, resolving schema conflicts and updating configurations.
"""

import sys
import os
from pathlib import Path

# Add the current directory to Python path for imports
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from db_consolidation.discovery import SQLiteDatabaseDiscoveryService
from db_consolidation.migration_engine import SQLiteMigrationEngine
from db_consolidation.config_updater import PythonConfigUpdater
from db_consolidation.schema_validator import SchemaValidator, SchemaConflictType


def main():
    """Main consolidation function for AIFood databases."""
    
    print("🍽️  AIFood Database Consolidation Tool")
    print("=" * 50)
    
    # Step 1: Discover existing databases
    print("\n🔍 Step 1: Discovering AIFood databases...")
    discovery_service = SQLiteDatabaseDiscoveryService()
    databases = discovery_service.scan_for_databases('.')
    
    if not databases:
        print("❌ No databases found in current directory")
        return 1
    
    print(f"Found {len(databases)} databases:")
    total_size = 0
    total_rows = 0
    
    for db in databases:
        print(f"  📁 {db.path}")
        print(f"     Size: {db.size_bytes:,} bytes")
        print(f"     Tables: {len(db.tables)}")
        print(f"     Rows: {db.get_total_rows():,}")
        total_size += db.size_bytes
        total_rows += db.get_total_rows()
    
    print(f"\n📊 Total: {total_size:,} bytes, {total_rows:,} rows")
    
    if len(databases) < 2:
        print("✅ Only one database found - no consolidation needed")
        return 0
    
    # Step 2: Schema analysis
    print("\n🔧 Step 2: Analyzing schema compatibility...")
    validator = SchemaValidator()
    compatibility_report = validator.validate_schema_compatibility(databases)
    
    print(f"Schema compatibility: {compatibility_report.compatibility_score:.1%}")
    print(f"Conflicts found: {len(compatibility_report.conflicts)}")
    
    if compatibility_report.has_critical_conflicts():
        print("⚠️  Critical conflicts detected - manual review may be needed")
    else:
        print("✅ No critical conflicts - consolidation can proceed safely")
    
    # Show key conflicts
    if compatibility_report.conflicts:
        print(f"\n📋 Key schema issues to be resolved:")
        missing_tables = compatibility_report.get_conflicts_by_type(
            SchemaConflictType.MISSING_TABLE
        )
        missing_columns = compatibility_report.get_conflicts_by_type(
            SchemaConflictType.MISSING_COLUMN
        )
        
        if missing_tables:
            print(f"  • {len(missing_tables)} missing tables will be created")
        if missing_columns:
            print(f"  • {len(missing_columns)} missing columns will be added")
    
    # Step 3: Get user confirmation
    print(f"\n🎯 Consolidation Plan:")
    print(f"  • Source databases: {len(databases)}")
    print(f"  • Target database: aifood_consolidated.db")
    print(f"  • Backup directory: ./consolidation_backups")
    print(f"  • Configuration files will be updated")
    
    response = input(f"\nProceed with consolidation? (y/N): ")
    if response.lower() != 'y':
        print("Consolidation cancelled")
        return 0
    
    # Step 4: Execute consolidation
    print(f"\n🚀 Step 3: Executing consolidation...")
    
    source_db_paths = [db.path for db in databases]
    target_db = "aifood_consolidated.db"
    backup_dir = "./consolidation_backups"
    
    # Remove target if it exists
    if Path(target_db).exists():
        Path(target_db).unlink()
        print(f"Removed existing target database")
    
    # Create migration engine
    engine = SQLiteMigrationEngine(backup_root=backup_dir)
    
    # Execute migration
    result = engine.execute_consolidation(source_db_paths, target_db)
    
    if result.success:
        print(f"\n✅ Consolidation completed successfully!")
        print(f"   Duration: {result.duration_seconds:.2f} seconds")
        print(f"   Tables migrated: {len(result.migrated_tables)}")
        
        # Show migration details
        print(f"\n📊 Migration Summary:")
        for table_name, row_count in result.migrated_tables.items():
            print(f"   • {table_name}: {row_count:,} rows")
        
        total_migrated = sum(result.migrated_tables.values())
        print(f"   Total rows migrated: {total_migrated:,}")
        
        if result.conflicts_resolved:
            print(f"   Conflicts resolved: {len(result.conflicts_resolved)}")
        
        # Show backup info
        print(f"\n💾 Backups created:")
        for backup in result.backup_info:
            print(f"   • {backup.get_backup_filename()}")
        
    else:
        print(f"\n❌ Consolidation failed!")
        print(f"   Error: {result.error_message}")
        
        if result.backup_info:
            print(f"\n💾 Backups were created - you can restore if needed:")
            for backup in result.backup_info:
                print(f"   • {backup.backup_path}")
        
        return 1
    
    # Step 5: Update configuration files
    print(f"\n🔧 Step 4: Updating configuration files...")
    
    config_updater = PythonConfigUpdater()
    config_files = config_updater.scan_config_files('.')
    
    if config_files:
        print(f"Found {len(config_files)} configuration files to update")
        
        # Create config backups
        config_backups = config_updater.backup_config_files(config_files)
        print(f"Created {len(config_backups)} configuration backups")
        
        # Update configurations
        updated_files = config_updater.update_database_paths(config_files, target_db)
        
        if updated_files:
            print(f"✅ Updated {len(updated_files)} configuration files:")
            for file_path in updated_files:
                print(f"   • {file_path}")
        else:
            print("⚠️  No configuration files were updated")
    else:
        print("No configuration files found to update")
    
    # Step 6: Final summary
    print(f"\n🎉 AIFood Database Consolidation Complete!")
    print(f"=" * 50)
    print(f"✅ Consolidated database: {target_db}")
    print(f"📁 Backup directory: {backup_dir}")
    print(f"🔧 Configuration files updated")
    
    # Verify the consolidated database
    final_db_info = discovery_service.get_database_metadata(target_db)
    print(f"\n📊 Consolidated Database Info:")
    print(f"   Size: {final_db_info.size_bytes:,} bytes")
    print(f"   Tables: {len(final_db_info.tables)}")
    print(f"   Total rows: {final_db_info.get_total_rows():,}")
    
    print(f"\n🚀 Next Steps:")
    print(f"   1. Test your AIFood application with the consolidated database")
    print(f"   2. If everything works, you can remove the old database files")
    print(f"   3. Keep the backups in {backup_dir} for safety")
    
    print(f"\n💡 The schema mismatch error you were experiencing should now be resolved!")
    
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        print("\n❌ Consolidation cancelled by user")
        sys.exit(1)
    except Exception as e:
        print(f"\n❌ Consolidation failed with error: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)