#!/usr/bin/env python3
"""
Database Consolidation CLI Tool for AIFood

This tool consolidates multiple SQLite databases into a single database
while preserving data integrity and providing rollback capabilities.
"""

import argparse
import sys
import logging
from pathlib import Path
from typing import List

from .discovery import SQLiteDatabaseDiscoveryService
from .migration_engine import SQLiteMigrationEngine
from .config_updater import PythonConfigUpdater


def setup_logging(verbose: bool = False):
    """Setup logging configuration."""
    level = logging.DEBUG if verbose else logging.INFO
    logging.basicConfig(
        level=level,
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
    )


def discover_databases(root_path: str) -> List[str]:
    """Discover all databases in the given path."""
    discovery_service = SQLiteDatabaseDiscoveryService()
    databases = discovery_service.scan_for_databases(root_path)
    
    print(f"🔍 Found {len(databases)} databases:")
    for db in databases:
        print(f"  📁 {db.path} ({db.size_bytes:,} bytes, {len(db.tables)} tables)")
    
    return [db.path for db in databases]


def consolidate_databases(source_dbs: List[str], target_db: str, backup_dir: str = None) -> bool:
    """Consolidate multiple databases into one."""
    print(f"\n🔄 Starting consolidation...")
    print(f"   Sources: {len(source_dbs)} databases")
    print(f"   Target: {target_db}")
    
    # Create migration engine
    engine = SQLiteMigrationEngine(backup_root=backup_dir)
    
    # Execute consolidation
    result = engine.execute_consolidation(source_dbs, target_db)
    
    if result.success:
        print(f"\n✅ Consolidation completed successfully!")
        print(f"   Duration: {result.duration_seconds:.2f} seconds")
        print(f"   Tables migrated: {len(result.migrated_tables)}")
        print(f"   Total rows: {sum(result.migrated_tables.values()):,}")
        print(f"   Conflicts resolved: {len(result.conflicts_resolved)}")
        
        if result.warnings:
            print(f"\n⚠️  Warnings:")
            for warning in result.warnings:
                print(f"   - {warning}")
        
        return True
    else:
        print(f"\n❌ Consolidation failed!")
        print(f"   Error: {result.error_message}")
        print(f"   Duration: {result.duration_seconds:.2f} seconds")
        
        if result.backup_info:
            print(f"\n💾 Backups created - you can rollback if needed:")
            for backup in result.backup_info:
                print(f"   - {backup.backup_path}")
        
        return False


def update_configurations(root_path: str, new_db_path: str) -> bool:
    """Update configuration files to use the new database."""
    print(f"\n🔧 Updating configuration files...")
    
    config_updater = PythonConfigUpdater()
    
    # Find config files
    config_files = config_updater.scan_config_files(root_path)
    print(f"   Found {len(config_files)} configuration files")
    
    if not config_files:
        print("   No configuration files found to update")
        return True
    
    # Create backups
    backups = config_updater.backup_config_files(config_files)
    print(f"   Created {len(backups)} configuration backups")
    
    # Update files
    updated_files = config_updater.update_database_paths(config_files, new_db_path)
    
    print(f"   Updated {len(updated_files)} configuration files")
    
    if updated_files:
        print(f"\n📝 Updated files:")
        for file_path in updated_files:
            print(f"   - {file_path}")
    
    return len(updated_files) > 0


def main():
    """Main CLI entry point."""
    parser = argparse.ArgumentParser(
        description="Consolidate multiple SQLite databases into one",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Discover databases in current directory
  python -m db_consolidation.cli --discover .
  
  # Consolidate all databases in current directory
  python -m db_consolidation.cli --consolidate . --target consolidated.db
  
  # Consolidate specific databases
  python -m db_consolidation.cli --sources db1.db db2.db --target merged.db
        """
    )
    
    parser.add_argument('--discover', metavar='PATH', 
                       help='Discover databases in the specified path')
    
    parser.add_argument('--consolidate', metavar='PATH',
                       help='Consolidate all databases found in the specified path')
    
    parser.add_argument('--sources', nargs='+', metavar='DB',
                       help='Specific source database files to consolidate')
    
    parser.add_argument('--target', metavar='DB', default='consolidated.db',
                       help='Target database file (default: consolidated.db)')
    
    parser.add_argument('--backup-dir', metavar='DIR', default='./backups',
                       help='Directory for backup files (default: ./backups)')
    
    parser.add_argument('--update-config', action='store_true',
                       help='Update configuration files to use consolidated database')
    
    parser.add_argument('--config-root', metavar='PATH', default='.',
                       help='Root path to search for configuration files (default: .)')
    
    parser.add_argument('--dry-run', action='store_true',
                       help='Show what would be done without making changes')
    
    parser.add_argument('--verbose', '-v', action='store_true',
                       help='Enable verbose logging')
    
    args = parser.parse_args()
    
    # Setup logging
    setup_logging(args.verbose)
    
    # Validate arguments
    if not any([args.discover, args.consolidate, args.sources]):
        parser.error("Must specify --discover, --consolidate, or --sources")
    
    try:
        # Discovery mode
        if args.discover:
            discover_databases(args.discover)
            return 0
        
        # Determine source databases
        source_dbs = []
        if args.consolidate:
            source_dbs = discover_databases(args.consolidate)
        elif args.sources:
            source_dbs = args.sources
            print(f"🎯 Using specified source databases:")
            for db in source_dbs:
                if Path(db).exists():
                    size = Path(db).stat().st_size
                    print(f"  📁 {db} ({size:,} bytes)")
                else:
                    print(f"  ❌ {db} (not found)")
                    return 1
        
        if not source_dbs:
            print("❌ No source databases found")
            return 1
        
        if len(source_dbs) < 2:
            print("⚠️  Only one database found - consolidation not needed")
            return 0
        
        # Check if target already exists
        if Path(args.target).exists():
            response = input(f"Target database {args.target} already exists. Overwrite? (y/N): ")
            if response.lower() != 'y':
                print("Consolidation cancelled")
                return 0
        
        if args.dry_run:
            print(f"\n🔍 DRY RUN - Would consolidate:")
            print(f"   Sources: {source_dbs}")
            print(f"   Target: {args.target}")
            print(f"   Backup dir: {args.backup_dir}")
            if args.update_config:
                print(f"   Config root: {args.config_root}")
            return 0
        
        # Perform consolidation
        success = consolidate_databases(source_dbs, args.target, args.backup_dir)
        
        if not success:
            return 1
        
        # Update configuration files if requested
        if args.update_config:
            config_success = update_configurations(args.config_root, args.target)
            if not config_success:
                print("⚠️  Configuration update had issues, but consolidation succeeded")
        
        print(f"\n🎉 Database consolidation completed successfully!")
        print(f"   Consolidated database: {args.target}")
        print(f"   Backup directory: {args.backup_dir}")
        
        return 0
        
    except KeyboardInterrupt:
        print("\n❌ Consolidation cancelled by user")
        return 1
    except Exception as e:
        print(f"\n❌ Consolidation failed: {e}")
        if args.verbose:
            import traceback
            traceback.print_exc()
        return 1


if __name__ == '__main__':
    sys.exit(main())