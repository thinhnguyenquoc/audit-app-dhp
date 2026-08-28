from abc import ABC, abstractmethod
from pathlib import Path

from performance_kit.models import EnvironmentConfig, PerformanceResult, Scenario, Workload


class LoadEngine(ABC):
    """
    Abstract Base Class defining the load engine interface.
    
    Any load engine (Locust, k6, JMeter, Vegeta, etc.) must implement
    this interface and normalize its execution output into the engine-agnostic
    `PerformanceResult` model.
    """

    @property
    @abstractmethod
    def name(self) -> str:
        """Name of the engine (e.g. 'locust', 'k6', 'jmeter')."""
        pass

    @abstractmethod
    def run(
        self,
        scenario: Scenario,
        workload: Workload,
        environment: EnvironmentConfig,
        output_dir: Path,
    ) -> PerformanceResult:
        """
        Execute the workload against the target scenario and environment.
        
        Args:
            scenario: Engine-agnostic scenario definition (endpoint, method, headers, etc.)
            workload: Workload profile (users, spawn rate, duration)
            environment: Target environment config (base_url, default_headers)
            output_dir: Working directory for engine artifacts / logs / metrics
            
        Returns:
            Normalized PerformanceResult instance
        """
        pass
