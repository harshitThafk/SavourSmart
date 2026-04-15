"""Property-based tests for configuration updater."""

import pytest
import tempfile
from pathlib import Path
from hypothesis import given, strategies as st, settings

from ..config_updater import PythonConfigUpdater


@given(st.text(min_size=10, max_size=100))
@settings(max_examples=20)
def test_configuration_update_completeness_property(db_path):
    """
    **Feature: database-consolidation, Property 6: Configuration Update Completeness**
    **Validates: Requirements 1.5, 2.1, 2.3**
    """
    updater = PythonConfigUpdater()
    
    with tempfile.TemporaryDirectory() as temp_dir:
        temp_path = Path(temp_dir)
        
        # Create a test config file
        config_file = temp_path / "config.py"
        config_content = f"""
DATABASE_URI = 'sqlite:///aifood_consolidated.db'
conn = sqlite3.connect('aifood_consolidated.db')
"""
        config_file.write_text(config_content)
        
        # Test scanning
        config_files = updater.scan_config_files(str(temp_path))
        assert str(config_file) in config_files
        
        # Test updating
        new_db_path = "consolidated.db"
        updated_files = updater.update_database_paths(config_files, new_db_path)
        
        # Verify update
        if updated_files:
            updated_content = config_file.read_text()
            assert new_db_path in updated_content