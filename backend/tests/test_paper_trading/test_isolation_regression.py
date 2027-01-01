"""Regression tests for database isolation between tests and runtime.

These tests verify that:
1. Automated tests use isolated temporary databases
2. Test execution never modifies the runtime database (paper_trading.db)
3. The singleton pattern properly isolates test instances
4. Runtime data is preserved across test runs
"""

from __future__ import annotations

import os
import tempfile
from decimal import Decimal
from datetime import datetime, timezone
from uuid import uuid4

import pytest

from app.paper_trading.config import (
    PaperTradingConfig,
    OrderType,
    TimeInForce,
    OrderSide,
    OrderStatus,
)
from app.paper_trading.models import (
    Account,
    Order,
    Fill,
    Position,
)
from app.paper_trading.persistence import (
    PaperTradingDatabase,
    DatabaseConfig,
    get_db,
    set_db_override,
    clear_db_override,
)


# Path to the runtime database (should NOT be modified by tests)
RUNTIME_DB_PATH = "paper_trading.db"


class TestDatabaseIsolation:
    """Tests proving test databases are isolated from runtime database."""

    def setup_method(self):
        """Clear any test override before each test."""
        clear_db_override()

    def teardown_method(self):
        """Clear any test override after each test."""
        clear_db_override()

    def test_runtime_database_exists_and_unmodified_by_tests(self):
        """Verify runtime database exists and test operations don't modify it."""
        # Record initial state of runtime database
        runtime_accounts_before = []
        if os.path.exists(RUNTIME_DB_PATH):
            runtime_db = PaperTradingDatabase(DatabaseConfig(path=RUNTIME_DB_PATH))
            runtime_accounts_before = runtime_db.list_accounts(active_only=False)

        # Create test database and perform operations
        with tempfile.NamedTemporaryFile(suffix='.db', delete=False) as f:
            test_db_path = f.name
        try:
            test_config = DatabaseConfig(path=test_db_path)
            test_db = PaperTradingDatabase(test_config)

            # Create account in test database
            test_account = Account(
                id="test-isolation-account",
                name="Test Isolation Account",
                initial_equity=Decimal("100000"),
                cash_balance=Decimal("100000"),
                buying_power=Decimal("200000"),
                currency="USD",
                leverage=Decimal("1.0"),
                created_at=datetime.now(timezone.utc),
                updated_at=datetime.now(timezone.utc),
                is_active=True,
            )
            test_db.create_account(test_account)

            # Verify test database has the account
            test_accounts = test_db.list_accounts(active_only=False)
            assert len(test_accounts) == 1
            assert test_accounts[0].id == "test-isolation-account"

        finally:
            # Clean up test database - close connection first on Windows
            test_db.close()
            if os.path.exists(test_db_path):
                os.unlink(test_db_path)

        # Verify runtime database is UNCHANGED
        if os.path.exists(RUNTIME_DB_PATH):
            runtime_db = PaperTradingDatabase(DatabaseConfig(path=RUNTIME_DB_PATH))
            runtime_accounts_after = runtime_db.list_accounts(active_only=False)
            assert runtime_accounts_after == runtime_accounts_before, \
                "Runtime database was modified by test operations!"

    def test_override_mechanism_isolates_tests(self):
        """Verify set_db_override() properly isolates test database from singleton."""
        with tempfile.NamedTemporaryFile(suffix='.db', delete=False) as f:
            test_db_path = f.name
        try:
            test_config = DatabaseConfig(path=test_db_path)
            test_db = PaperTradingDatabase(test_config)

            # Override the global get_db() to use our test database
            set_db_override(test_db)

            # get_db() should now return our test instance
            db_from_get = get_db()
            assert db_from_get is test_db
            assert db_from_get.config.path == test_db_path

            # Create account via get_db()
            account = Account(
                id="test-override-account",
                name="Test Override Account",
                initial_equity=Decimal("100000"),
                cash_balance=Decimal("100000"),
                buying_power=Decimal("200000"),
                currency="USD",
                leverage=Decimal("1.0"),
                created_at=datetime.now(timezone.utc),
                updated_at=datetime.now(timezone.utc),
                is_active=True,
            )
            db_from_get.create_account(account)

            # Verify it's in test database
            loaded = test_db.get_account("test-override-account")
            assert loaded is not None
            assert loaded.id == "test-override-account"

        finally:
            test_db.close()
            clear_db_override()
            if os.path.exists(test_db_path):
                os.unlink(test_db_path)

    def test_clear_override_restores_singleton(self):
        """Verify clear_db_override() restores singleton and resets instance."""
        with tempfile.NamedTemporaryFile(suffix='.db', delete=False) as f:
            test_db_path = f.name
        try:
            test_config = DatabaseConfig(path=test_db_path)
            test_db = PaperTradingDatabase(test_config)

            # Set override
            set_db_override(test_db)
            assert get_db() is test_db

            # Clear override
            clear_db_override()

            # get_db() should now return a new singleton instance
            # (not the test database)
            singleton = get_db()
            assert singleton is not test_db
            assert singleton.config.path == "paper_trading.db"

        finally:
            test_db.close()
            if os.path.exists(test_db_path):
                os.unlink(test_db_path)

    def test_multiple_test_instances_are_isolated(self):
        """Verify multiple test databases don't share state."""
        with tempfile.NamedTemporaryFile(suffix='.db', delete=False) as f1:
            test_db_path1 = f1.name
        with tempfile.NamedTemporaryFile(suffix='.db', delete=False) as f2:
            test_db_path2 = f2.name

        try:
            # Create two isolated test databases
            db1 = PaperTradingDatabase(DatabaseConfig(path=test_db_path1))
            db2 = PaperTradingDatabase(DatabaseConfig(path=test_db_path2))

            # Create different accounts in each
            account1 = Account(
                id="account-db1",
                name="Account in DB1",
                initial_equity=Decimal("100000"),
                cash_balance=Decimal("100000"),
                buying_power=Decimal("200000"),
                currency="USD",
                leverage=Decimal("1.0"),
                created_at=datetime.now(timezone.utc),
                updated_at=datetime.now(timezone.utc),
                is_active=True,
            )
            account2 = Account(
                id="account-db2",
                name="Account in DB2",
                initial_equity=Decimal("200000"),
                cash_balance=Decimal("200000"),
                buying_power=Decimal("400000"),
                currency="USD",
                leverage=Decimal("1.0"),
                created_at=datetime.now(timezone.utc),
                updated_at=datetime.now(timezone.utc),
                is_active=True,
            )

            db1.create_account(account1)
            db2.create_account(account2)

            # Verify isolation
            accounts1 = db1.list_accounts()
            accounts2 = db2.list_accounts()

            assert len(accounts1) == 1
            assert accounts1[0].id == "account-db1"
            assert len(accounts2) == 1
            assert accounts2[0].id == "account-db2"

            # Cross-check: db1 should not see account2, db2 should not see account1
            assert db1.get_account("account-db2") is None
            assert db2.get_account("account-db1") is None

        finally:
            db1.close()
            db2.close()
            for path in [test_db_path1, test_db_path2]:
                if os.path.exists(path):
                    os.unlink(path)

    def test_singleton_config_awareness(self):
        """Verify singleton get_instance() respects config differences."""
        with tempfile.NamedTemporaryFile(suffix='.db', delete=False) as f1:
            test_db_path1 = f1.name
        with tempfile.NamedTemporaryFile(suffix='.db', delete=False) as f2:
            test_db_path2 = f2.name

        try:
            # Clear any existing singleton
            PaperTradingDatabase.reset_instance()

            # Get instance with first config
            config1 = DatabaseConfig(path=test_db_path1)
            instance1 = PaperTradingDatabase.get_instance(config1)

            # Get instance with same config - should return same instance
            instance1_again = PaperTradingDatabase.get_instance(config1)
            assert instance1 is instance1_again

            # Get instance with different config - should create new instance
            config2 = DatabaseConfig(path=test_db_path2)
            instance2 = PaperTradingDatabase.get_instance(config2)
            assert instance2 is not instance1
            assert instance2.config.path == test_db_path2

            # Reset and verify new instance with config1
            PaperTradingDatabase.reset_instance()
            instance1_new = PaperTradingDatabase.get_instance(config1)
            assert instance1_new is not instance1  # New instance after reset

        finally:
            instance1.close() if instance1 else None
            instance2.close() if instance2 else None
            instance1_new.close() if instance1_new else None
            PaperTradingDatabase.reset_instance()
            for path in [test_db_path1, test_db_path2]:
                if os.path.exists(path):
                    os.unlink(path)

    def test_memory_database_isolation(self):
        """Verify :memory: databases are properly isolated per instance."""
        # Create two in-memory databases
        db1 = PaperTradingDatabase(DatabaseConfig(path=":memory:"))
        db2 = PaperTradingDatabase(DatabaseConfig(path=":memory:"))

        # Create accounts in each
        account1 = Account(
            id="mem-account-1",
            name="Memory Account 1",
            initial_equity=Decimal("100000"),
            cash_balance=Decimal("100000"),
            buying_power=Decimal("200000"),
            currency="USD",
            leverage=Decimal("1.0"),
            created_at=datetime.now(timezone.utc),
            updated_at=datetime.now(timezone.utc),
            is_active=True,
        )
        account2 = Account(
            id="mem-account-2",
            name="Memory Account 2",
            initial_equity=Decimal("100000"),
            cash_balance=Decimal("100000"),
            buying_power=Decimal("200000"),
            currency="USD",
            leverage=Decimal("1.0"),
            created_at=datetime.now(timezone.utc),
            updated_at=datetime.now(timezone.utc),
            is_active=True,
        )

        db1.create_account(account1)
        db2.create_account(account2)

        # Verify isolation - each in-memory DB has its own data
        accounts1 = db1.list_accounts()
        accounts2 = db2.list_accounts()

        assert len(accounts1) == 1
        assert accounts1[0].id == "mem-account-1"
        assert len(accounts2) == 1
        assert accounts2[0].id == "mem-account-2"

        # They should NOT see each other's data
        assert db1.get_account("mem-account-2") is None
        assert db2.get_account("mem-account-1") is None


class TestRuntimeDataPreservation:
    """Tests ensuring runtime data is never deleted or overwritten by tests."""

    def setup_method(self):
        clear_db_override()

    def teardown_method(self):
        clear_db_override()

    def test_runtime_accounts_preserved_after_test_suite(self):
        """Verify existing runtime accounts are never deleted by test operations."""
        if not os.path.exists(RUNTIME_DB_PATH):
            pytest.skip("No runtime database exists - skipping preservation test")

        # Record initial runtime accounts
        runtime_db = PaperTradingDatabase(DatabaseConfig(path=RUNTIME_DB_PATH))
        initial_accounts = runtime_db.list_accounts(active_only=False)
        initial_count = len(initial_accounts)
        initial_ids = {a.id for a in initial_accounts}

        # Run a test-like operation using isolated database
        with tempfile.NamedTemporaryFile(suffix='.db', delete=False) as f:
            test_db_path = f.name
        try:
            test_db = PaperTradingDatabase(DatabaseConfig(path=test_db_path))
            test_db.create_account(Account(
                id="test-temp-account",
                name="Temporary Test Account",
                initial_equity=Decimal("50000"),
                cash_balance=Decimal("50000"),
                buying_power=Decimal("100000"),
                currency="USD",
                leverage=Decimal("1.0"),
                created_at=datetime.now(timezone.utc),
                updated_at=datetime.now(timezone.utc),
                is_active=True,
            ))
        finally:
            test_db.close()
            if os.path.exists(test_db_path):
                os.unlink(test_db_path)

        # Verify runtime database unchanged
        runtime_db_after = PaperTradingDatabase(DatabaseConfig(path=RUNTIME_DB_PATH))
        accounts_after = runtime_db_after.list_accounts(active_only=False)
        after_ids = {a.id for a in accounts_after}

        assert len(accounts_after) == initial_count, \
            f"Runtime account count changed: {initial_count} -> {len(accounts_after)}"
        assert after_ids == initial_ids, \
            "Runtime account IDs changed - data was modified!"

    def test_no_silent_migration_of_runtime_data(self):
        """Verify test operations don't silently migrate or copy runtime data."""
        if not os.path.exists(RUNTIME_DB_PATH):
            pytest.skip("No runtime database exists")

        runtime_db = PaperTradingDatabase(DatabaseConfig(path=RUNTIME_DB_PATH))
        initial_accounts = runtime_db.list_accounts(active_only=False)

        # Create a test database and perform operations
        with tempfile.NamedTemporaryFile(suffix='.db', delete=False) as f:
            test_db_path = f.name
        try:
            test_db = PaperTradingDatabase(DatabaseConfig(path=test_db_path))

            # Create test account
            test_account = Account(
                id="test-no-migration",
                name="Test No Migration",
                initial_equity=Decimal("100000"),
                cash_balance=Decimal("100000"),
                buying_power=Decimal("200000"),
                currency="USD",
                leverage=Decimal("1.0"),
                created_at=datetime.now(timezone.utc),
                updated_at=datetime.now(timezone.utc),
                is_active=True,
            )
            test_db.create_account(test_account)

            # Verify test database has ONLY the test account
            test_accounts = test_db.list_accounts(active_only=False)
            assert len(test_accounts) == 1
            assert test_accounts[0].id == "test-no-migration"

            # Verify NO runtime accounts were copied
            for acc in initial_accounts:
                assert test_db.get_account(acc.id) is None, \
                    f"Runtime account {acc.id} was silently copied to test database!"

        finally:
            test_db.close()
            if os.path.exists(test_db_path):
                os.unlink(test_db_path)


class TestTestInfrastructureCorrectness:
    """Tests verifying the test infrastructure itself is correct."""

    def test_test_integration_uses_override_correctly(self):
        """Verify test_integration.py pattern works correctly."""
        from app.paper_trading.persistence import set_db_override, clear_db_override

        with tempfile.NamedTemporaryFile(suffix='.db', delete=False) as f:
            test_db_path = f.name
        try:
            test_db = PaperTradingDatabase(DatabaseConfig(path=test_db_path))
            set_db_override(test_db)

            # This is what test_integration.py does
            db = get_db()
            assert db is test_db

            # Create account
            account = Account(
                id="integration-test",
                name="Integration Test",
                initial_equity=Decimal("100000"),
                cash_balance=Decimal("100000"),
                buying_power=Decimal("200000"),
                currency="USD",
                leverage=Decimal("1.0"),
                created_at=datetime.now(timezone.utc),
                updated_at=datetime.now(timezone.utc),
                is_active=True,
            )
            db.create_account(account)

            # Verify
            loaded = db.get_account("integration-test")
            assert loaded is not None

            clear_db_override()
            # After clear, get_db() should return singleton
            singleton = get_db()
            assert singleton is not test_db

        finally:
            test_db.close()
            if os.path.exists(test_db_path):
                os.unlink(test_db_path)

    def test_restart_recovery_uses_isolated_databases(self):
        """Verify restart recovery tests use isolated temp databases."""
        with tempfile.NamedTemporaryFile(suffix='.db', delete=False) as f:
            test_db_path = f.name
        try:
            # This is the pattern used in test_restart_recovery.py
            config = DatabaseConfig(path=test_db_path)
            db = PaperTradingDatabase(config)

            # Create and persist state
            account = Account(
                id="recovery-test",
                name="Recovery Test",
                initial_equity=Decimal("100000"),
                cash_balance=Decimal("90000"),
                buying_power=Decimal("180000"),
                margin_used=Decimal("10000"),
                maintenance_margin=Decimal("0"),
                currency="USD",
                leverage=Decimal("1.0"),
                created_at=datetime.now(timezone.utc),
                updated_at=datetime.now(timezone.utc),
                is_active=True,
            )
            db.create_account(account)

            # Simulate restart by creating new instance with same path
            db2 = PaperTradingDatabase(DatabaseConfig(path=test_db_path))
            restored = db2.get_account("recovery-test")

            assert restored is not None
            assert restored.id == "recovery-test"
            assert restored.cash_balance == Decimal("90000")

        finally:
            db.close()
            db2.close()
            if os.path.exists(test_db_path):
                os.unlink(test_db_path)

    def test_no_global_state_leakage_between_tests(self):
        """Verify no global state leaks between test runs."""
        # Create first test database
        with tempfile.NamedTemporaryFile(suffix='.db', delete=False) as f1:
            path1 = f1.name
        db1 = PaperTradingDatabase(DatabaseConfig(path=path1))
        db1.create_account(Account(
            id="leak-test-1",
            name="Leak Test 1",
            initial_equity=Decimal("100000"),
            cash_balance=Decimal("100000"),
            buying_power=Decimal("200000"),
            currency="USD",
            leverage=Decimal("1.0"),
            created_at=datetime.now(timezone.utc),
            updated_at=datetime.now(timezone.utc),
            is_active=True,
        ))

        # Create second test database
        with tempfile.NamedTemporaryFile(suffix='.db', delete=False) as f2:
            path2 = f2.name
        db2 = PaperTradingDatabase(DatabaseConfig(path=path2))
        db2.create_account(Account(
            id="leak-test-2",
            name="Leak Test 2",
            initial_equity=Decimal("100000"),
            cash_balance=Decimal("100000"),
            buying_power=Decimal("200000"),
            currency="USD",
            leverage=Decimal("1.0"),
            created_at=datetime.now(timezone.utc),
            updated_at=datetime.now(timezone.utc),
            is_active=True,
        ))

        # Verify no leakage
        assert db1.get_account("leak-test-2") is None
        assert db2.get_account("leak-test-1") is None

        # Clean up
        db1.close()
        db2.close()
        os.unlink(path1)
        os.unlink(path2)


if __name__ == "__main__":
    pytest.main([__file__, "-v"])