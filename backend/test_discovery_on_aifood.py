#!/usr/bin/env python3
"""
Test the discovery service on actual AIFood databases.
"""

from db_consolidation.discovery import SQLiteDatabaseDiscoveryService

def test_aifood_discovery():
    """Test discovery service on actual AIFood databases."""
    discovery_service = SQLiteDatabaseDiscoveryService()
    
    # Scan the current directory for databases
    databases = discovery_service.scan_for_databases('.')
    
    print(f"Found {len(databases)} databases:")
    for db in databases:
        print(f"\n📁 Database: {db.path}")
        print(f"   Size: {db.size_bytes:,} bytes")
        print(f"   SQLite Version: {db.sqlite_version}")
        print(f"   Last Modified: {db.last_modified}")
        print(f"   Tables: {len(db.tables)}")
        
        for table in db.tables:
            print(f"     - {table.name}: {table.row_count} rows, {len(table.schema)} columns")
            
            # Show primary keys
            pk_cols = [col.name for col in table.schema if col.is_primary_key]
            if pk_cols:
                print(f"       Primary Keys: {', '.join(pk_cols)}")
            
            # Show foreign keys
            if table.foreign_keys:
                print(f"       Foreign Keys: {len(table.foreign_keys)}")
    
    # Generate summary
    summary = discovery_service.get_database_summary(databases)
    print(f"\n📊 Summary:")
    print(f"   Total Databases: {summary['total_databases']}")
    print(f"   Total Size: {summary['total_size_bytes']:,} bytes")
    print(f"   Total Tables: {summary['total_tables']}")
    print(f"   Total Rows: {summary['total_rows']:,}")
    print(f"   Unique Table Names: {', '.join(sorted(summary['unique_table_names']))}")
    
    if summary['databases_by_size']:
        print(f"\n📈 Databases by Size:")
        for path, size in summary['databases_by_size']:
            print(f"   {path}: {size:,} bytes")

if __name__ == "__main__":
    test_aifood_discovery()