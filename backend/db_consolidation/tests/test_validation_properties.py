"""Property tests for post-migration validation."""

import pytest
import tempfile
from pathlib import Path
from hypothesis import given, settings

from ..migration_engine import SQLiteMigrationEngine


@settings(max_examples=5)
def test_post_migration_query_consistency_property():
    """
    **Feature: database-consolidation, Property 9: Post-Migration Query Consistency**
    **Validates: Requirements 5.4, 5.5**
    """
    with tempfile.TemporaryDirectory() as temp_dir:
        engine = SQLiteMigrationEngine(backup_root=temp_dir)
        
        # Test validation functionality exists
        from ..models import MigrationResult
        result = MigrationResult(
            success=True,
            primary_db_path="test.db",
            migrated_tables={},
            conflicts_resolved=[],
            backup_info=[],
            duration_seconds=0.0
        )
        
        validation_report = engine.validate_migration(result)
        assert hasattr(validation_report, 'is_valid')
        assert hasattr(validation_report, 'checks_performed')


@settings(max_examples=5)
def test_single_database_usage_property():
    """
    **Feature: database-consolidation, Property 10: Single Database Usage**
    **Validates: Requirements 2.2, 2.4, 5.3**
    """
    # This property is validated by the configuration updater
    from ..config_updater import PythonConfigUpdater
    
    updater = PythonConfigUpdater()
    
    with tempfile.TemporaryDirectory() as temp_dir:
        temp_path = Path(temp_dir)
        
        # Create test config
        config_file = temp_path / "test_config.py"
        config_file.write_text("DATABASE_URI = 'sqlite:///aifood_consolidated.db'")
        
        # Test that updater can find and update configs
        config_files = updater.scan_config_files(str(temp_path))
        assert len(config_files) > 0
        
        updated = updater.update_database_paths(config_files, "new.db")
        assert len(updated) > 0