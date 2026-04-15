#!/usr/bin/env python3
"""
Test the schema validator on actual AIFood databases.
"""

from db_consolidation.discovery import SQLiteDatabaseDiscoveryService
from db_consolidation.schema_validator import SchemaValidator

def test_aifood_schema_validation():
    """Test schema validator on actual AIFood databases."""
    
    # Discover existing databases
    discovery_service = SQLiteDatabaseDiscoveryService()
    databases = discovery_service.scan_for_databases('.')
    
    print(f"🔍 Analyzing schema compatibility for {len(databases)} databases:")
    for db in databases:
        print(f"  - {db.path} ({len(db.tables)} tables)")
    
    if len(databases) < 2:
        print("Need at least 2 databases for schema comparison")
        return
    
    # Create schema validator
    validator = SchemaValidator()
    
    # Analyze compatibility
    print(f"\n📊 Running schema compatibility analysis...")
    report = validator.validate_schema_compatibility(databases)
    
    print(f"\n📋 Schema Compatibility Report")
    print(f"=" * 50)
    print(f"Databases analyzed: {len(report.databases_analyzed)}")
    print(f"Total tables found: {report.total_tables}")
    print(f"Compatible tables: {len(report.compatible_tables)}")
    print(f"Conflicts found: {len(report.conflicts)}")
    print(f"Compatibility score: {report.compatibility_score:.2%}")
    
    if report.has_critical_conflicts():
        print(f"⚠️  CRITICAL CONFLICTS DETECTED - Manual review required")
    else:
        print(f"✅ No critical conflicts - Consolidation should proceed smoothly")
    
    # Show compatible tables
    if report.compatible_tables:
        print(f"\n✅ Compatible Tables ({len(report.compatible_tables)}):")
        for table_name in sorted(report.compatible_tables):
            print(f"  - {table_name}")
    
    # Show conflicts by type
    if report.conflicts:
        print(f"\n⚠️  Schema Conflicts ({len(report.conflicts)}):")
        
        conflict_types = {}
        for conflict in report.conflicts:
            conflict_type = conflict.conflict_type.value
            if conflict_type not in conflict_types:
                conflict_types[conflict_type] = []
            conflict_types[conflict_type].append(conflict)
        
        for conflict_type, conflicts in conflict_types.items():
            print(f"\n  📌 {conflict_type.replace('_', ' ').title()} ({len(conflicts)}):")
            
            for conflict in conflicts:
                if conflict.column_name:
                    print(f"    - Table: {conflict.table_name}, Column: {conflict.column_name}")
                else:
                    print(f"    - Table: {conflict.table_name}")
                
                print(f"      Affected DBs: {len(conflict.databases_affected)}")
                for db_path in conflict.databases_affected:
                    print(f"        • {db_path}")
                
                if conflict.details:
                    if 'types_by_db' in conflict.details:
                        print(f"      Type variations:")
                        for db_path, type_name in conflict.details['types_by_db'].items():
                            print(f"        • {db_path}: {type_name}")
                    
                    if 'existing_in' in conflict.details:
                        print(f"      Exists in: {', '.join(conflict.details['existing_in'])}")
                
                if conflict.recommended_strategy:
                    print(f"      Recommended: {conflict.recommended_strategy.value}")
                
                if conflict.resolution_sql:
                    print(f"      SQL: {conflict.resolution_sql}")
                
                print()
    
    # Generate unified schema
    print(f"\n🔧 Generating unified schema...")
    unified_schema = validator.generate_unified_schema(databases)
    
    print(f"\n📐 Unified Schema ({len(unified_schema)} tables):")
    for table_name, table_info in unified_schema.items():
        print(f"\n  📋 Table: {table_name}")
        print(f"     Total rows (sum): {table_info.row_count}")
        print(f"     Columns: {len(table_info.schema)}")
        
        for column in table_info.schema:
            flags = []
            if column.is_primary_key:
                flags.append("PK")
            if not column.is_nullable:
                flags.append("NOT NULL")
            if column.is_foreign_key:
                flags.append(f"FK -> {column.foreign_table}.{column.foreign_column}")
            
            flag_str = f" ({', '.join(flags)})" if flags else ""
            print(f"       - {column.name}: {column.type}{flag_str}")
    
    # Check foreign key integrity
    print(f"\n🔗 Checking foreign key integrity...")
    fk_conflicts = validator.validate_foreign_key_integrity(databases)
    
    if fk_conflicts:
        print(f"⚠️  Found {len(fk_conflicts)} foreign key conflicts:")
        for conflict in fk_conflicts:
            print(f"  - {conflict.table_name}.{conflict.column_name}")
            print(f"    Missing referenced table: {conflict.details.get('missing_referenced_table')}")
    else:
        print(f"✅ No foreign key conflicts detected")
    
    print(f"\n🎯 Summary:")
    print(f"  • Schema compatibility: {report.compatibility_score:.1%}")
    print(f"  • Conflicts to resolve: {len(report.conflicts)}")
    print(f"  • Critical conflicts: {'Yes' if report.has_critical_conflicts() else 'No'}")
    print(f"  • Ready for consolidation: {'No' if report.has_critical_conflicts() else 'Yes'}")

if __name__ == "__main__":
    test_aifood_schema_validation()