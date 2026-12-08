#!/usr/bin/env python
"""
Run pytest with proper output handling for Python 3.13 on Windows.
Workaround for pytest capture bug with PowerShell redirection.
"""
import sys
import pytest

if __name__ == "__main__":
    # Run pytest with capture disabled to avoid the closed file bug
    # and write results to a file
    args = [
        "--capture=no",  # Disable output capture (fixes the bug)
        "--tb=short",    # Short traceback format
        "-v",            # Verbose
        "--junit-xml=test-results.xml",  # Also output JUnit XML
    ]
    
    # Run tests and capture exit code
    exit_code = pytest.main(args)
    
    # Exit with the same code pytest returned
    sys.exit(exit_code)
