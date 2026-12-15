"""Every test gets a throwaway Airflow home, set before Airflow is imported: otherwise importing it
creates ~/airflow, and a test must never touch the service's own home."""

import os
import tempfile

os.environ["AIRFLOW_HOME"] = tempfile.mkdtemp(prefix="grumble-airflow-test-")
