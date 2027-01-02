# LANBridge

LANBridge will let small IT teams check private network devices from a central dashboard. An agent inside each office will send readings over an outbound connection.

**Phase 4** adds metric history to the paired Python monitoring agent. Query raw readings or hourly, daily and weekly averages in Swagger. PostgreSQL keeps pending work while Redis or Celery is down. The web dashboard is planned for Phase 5.

- [Install the API and workers](docs/Setup.md)
- [Test Phase 4 in PowerShell](docs/ManualTesting.md#phase-4)

- [Test the monitoring agent](docs/ManualTesting.md#phase-3)
- [Manual Phase 2 tests](docs/ManualTesting.md)
- [Phase progress and verification](docs/Phase.md)
- [Feature list and release scope](docs/Feature.md)
- [Architecture and data flow](docs/Architecture.md)
- [Operational workflow](docs/Workflow.md)
- [API reference](docs/API.md)
