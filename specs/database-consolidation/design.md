# Database Consolidation Design Document

## Overview

The AIFood application currently operates with three separate SQLite database files:
- `AIFood/backend/saffron.db` (36KB, 7 tables, active data)
- `AIFood/backend/instance/saffron.db` (49KB, 7 tables, some data)  
- `AIFood/backend/instance/data/app.db` (24KB, 4 tables, minimal data)

This design consolidates all data into a single primary database while ensuring zero data loss, maintaining referential integrity, and providing rollback capabilities. The consolidation will be implemented as a standalone migration tool that can be run safely before updating application configurations.

## Architecture

### Component Overview

```
┌─────────────────────────────────────────────────────────────┐
│                Database Consolidation System                │
├─────────────────────────────────────────────────────────────┤
│  ┌─────────────────┐  ┌─────────────────┐  ┌─────────────┐ │
│  │ Database        │  │ Migration       │  │ Backup      │ │
│  │ Discovery       │  │ Engine          │  │ Manager     │ │
│  │ Service         │  │                 │  │             │ │
│  └─────────────────┘  └─────────────────┘  └─────────────┘ │
│           │                     │                   │       │
│           └─────────────────────┼───────────────────┘       │
│                                 │                           │
│  ┌─────────────────┐  ┌─────────────────┐  ┌─────────────┐ │
│  │ Schema          │  │ Data Merger     │  │ Config      │ │
│  │ Validator       │  │                 │  │ Updater     │ │
│  │                 │  │                 │  │             │ │
│  └─────────────────┘  └─────────────────┘  └─────────────┘ │
└─────────────────────────────────────────────────────────────┘
                                │
                                ▼
                    ┌─────────────────────┐
                    │   Primary Database  │
                    │   (saffron_main.db) │
                    └─────────────────────┘
```

### Migration Flow

1. **Discovery Phase**: Scan filesystem for database files
2. **Backup Phase**: Create timestamped backups of all existing databases
3. **Schema Analysis**: Validate table structures across databases
4. **Data Consolidation**: Merge data with conflict resolution
5. **Validation Phase**: Verify data integrity and completeness
6. **Configuration Update**: Update all application files to use primary database
7. **Cleanup Phase**: Archive legacy databases

## Components and Interfaces

### Database Discovery Service

**Purpose**: Locate and catalog all SQLite database files in the application directory structure.

**Interface**:
```python
class DatabaseDiscoveryService:
    def scan_for_databases(self, root_path: str) -> List[DatabaseInfo]
    def validate_database_accessibility(self, db_path: str) -> bool
    def get_database_metadata(self, db_path: str) -> DatabaseMetadata
```

**Key Responsibilities**:
- Recursively scan directory structure for .db files
- Validate database file accessibility and integrity
- Extract metadata (file size, table count, row counts)

### Migration Engine

**Purpose**: Orchestrate the entire consolidation process with transaction safety.

**Interface**:
```python
class MigrationEngine:
    def execute_consolidation(self, source_dbs: List[str], target_db: str) -> MigrationResult
    def validate_migration(self, result: MigrationResult) -> ValidationReport
    def rollback_migration(self, backup_info: BackupInfo) -> RollbackResult
```

**Key Responsibilities**:
- Coordinate all migration phases
- Ensure atomic operations with rollback capability
- Generate detailed migration reports

### Data Merger

**Purpose**: Handle intelligent merging of data from multiple databases with conflict resolution.

**Interface**:
```python
class DataMerger:
    def merge_table_data(self, table_name: str, source_dbs: List[str], target_db: str) -> MergeResult
    def resolve_conflicts(self, conflicts: List[DataConflict]) -> ConflictResolution
    def preserve_relationships(self, foreign_keys: List[ForeignKeyConstraint]) -> None
```

**Conflict Resolution Strategy**:
- **Primary Key Conflicts**: Keep record with most recent timestamp
- **Unique Constraint Violations**: Merge non-conflicting fields, prefer most recent data
- **Foreign Key Dependencies**: Maintain referential integrity by updating references

### Backup Manager

**Purpose**: Create and manage database backups with restoration capabilities.

**Interface**:
```python
class BackupManager:
    def create_backup(self, db_path: str) -> BackupInfo
    def verify_backup_integrity(self, backup_info: BackupInfo) -> bool
    def restore_from_backup(self, backup_info: BackupInfo) -> RestoreResult
```

## Data Models

### Database Information Model
```python
@dataclass
class DatabaseInfo:
    path: str
    size_bytes: int
    tables: List[TableInfo]
    last_modified: datetime
    is_accessible: bool

@dataclass
class TableInfo:
    name: str
    row_count: int
    schema: List[ColumnInfo]
    
@dataclass
class ColumnInfo:
    name: str
    type: str
    is_primary_key: bool
    is_nullable: bool
```

### Migration Result Model
```python
@dataclass
class MigrationResult:
    success: bool
    primary_db_path: str
    migrated_tables: Dict[str, int]  # table_name -> row_count
    conflicts_resolved: List[ConflictResolution]
    backup_info: BackupInfo
    duration_seconds: float
    
@dataclass
class ConflictResolution:
    table_name: str
    conflict_type: str
    records_affected: int
    resolution_strategy: str
```

## Correctness Properties

*A property is a characteristic or behavior that should hold true across all valid executions of a system-essentially, a formal statement about what the system should do. Properties serve as the bridge between human-readable specifications and machine-verifiable correctness guarantees.*

### Property 1: Database Discovery Completeness
*For any* directory structure containing database files, the discovery service should find all SQLite database files and return accurate metadata for each
**Validates: Requirements 1.1**

### Property 2: Data Preservation During Migration
*For any* set of source databases, after migration all original records should be accessible in the primary database with identical content
**Validates: Requirements 3.1, 3.5**

### Property 3: Backup Creation Reliability
*For any* database file, creating a backup should produce a file that contains identical data and can be used to restore the original state
**Validates: Requirements 1.3, 4.1, 4.3**

### Property 4: Conflict Resolution Consistency
*For any* duplicate records across databases, the merger should consistently apply the same resolution strategy (most recent data wins) and preserve data integrity
**Validates: Requirements 3.2**

### Property 5: Referential Integrity Preservation
*For any* foreign key relationships in source databases, after migration all relationships should remain valid in the primary database
**Validates: Requirements 1.4, 3.3**

### Property 6: Configuration Update Completeness
*For any* application configuration file, after consolidation all database paths should reference only the primary database
**Validates: Requirements 1.5, 2.1, 2.3**

### Property 7: Rollback Restoration Accuracy
*For any* successful consolidation, performing a rollback should restore the system to a state functionally identical to the pre-consolidation state
**Validates: Requirements 4.2, 4.4, 4.5**

### Property 8: Migration Report Accuracy
*For any* completed migration, the generated report should contain accurate counts of transferred records and resolved conflicts
**Validates: Requirements 3.4**

### Property 9: Post-Migration Query Consistency
*For any* data query that worked before consolidation, the same query should return identical results after consolidation
**Validates: Requirements 5.4, 5.5**

### Property 10: Single Database Usage
*For any* database operation after consolidation, the system should only access the primary database and no legacy databases
**Validates: Requirements 2.2, 2.4, 5.3**

## Error Handling

### Migration Failures
- **Database Lock Errors**: Retry with exponential backoff, ensure application is stopped
- **Disk Space Issues**: Pre-flight check for required space (3x largest database size)
- **Corruption Detection**: Validate database integrity before and after operations
- **Partial Migration Failures**: Automatic rollback to previous state

### Backup Failures
- **Insufficient Permissions**: Clear error messages with required permission details
- **Backup Corruption**: Verify backup integrity immediately after creation
- **Storage Failures**: Multiple backup location options

### Rollback Scenarios
- **Configuration Restoration**: Restore all modified configuration files
- **Database Restoration**: Replace primary database with backed-up legacy databases
- **Verification**: Run application smoke tests to ensure functionality

## Testing Strategy

### Unit Testing Approach
- Test individual components (Discovery Service, Data Merger, Backup Manager) in isolation
- Mock database operations for fast, reliable tests
- Test error conditions and edge cases (empty databases, corrupted files, permission issues)
- Verify configuration file parsing and updating logic

### Property-Based Testing Approach
- Use **Hypothesis** (Python) as the property-based testing framework
- Configure each property test to run a minimum of 100 iterations
- Generate random database structures and data to test migration properties
- Test with various conflict scenarios (duplicate users, overlapping orders)
- Validate that all correctness properties hold across diverse input combinations

**Property Test Configuration**:
- Each property-based test will run 100+ iterations with randomly generated test data
- Tests will create temporary SQLite databases with random schemas and data
- Conflict scenarios will be generated to test duplicate resolution logic
- Foreign key relationships will be randomly created to test integrity preservation

### Integration Testing
- End-to-end migration testing with realistic database sizes
- Test rollback functionality with actual application startup
- Verify application functionality before and after consolidation
- Performance testing to ensure migration completes within reasonable time limits

### Test Data Generation
- Create realistic test databases with user, menu, order, and cart data
- Generate foreign key relationships between tables
- Introduce controlled conflicts (duplicate users, overlapping timestamps)
- Test with various database sizes (empty, small, medium datasets)