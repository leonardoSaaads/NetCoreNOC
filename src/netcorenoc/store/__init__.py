"""PostgreSQL persistence behind one small interface (ADR #452; SQLite until v0.30.0).

**One `Store`, one writer connection, one `store.lock`.** That is the load-bearing invariant of this
package and the reason it is a package of mixins over one object rather than several objects: F39
(`SECURITY-REVIEW-0.7.1.md` §4.2) exists precisely *because* the writer is shared by the engine
task and every API write, and v0.7.1's `write_txn` discipline is built on `store.lock` being the
one mutual exclusion for it.

**Reads are the exception PostgreSQL made possible.** A console read runs inside
:meth:`Store.reading` on a pooled, read-only connection in its own snapshot, and takes no lock: it
cannot see an uncommitted batch, so it cannot observe half of one, and it no longer waits for one.

`store.lock` is a contract for **callers** — `Engine._commit_batch`, `Engine.maintenance` and
`Perimeter.write_txn` take it; no method in this package does. See
`tests/store/test_store_concurrency.py`, which is the control.

Hand-written SQL, plain-SQL migrations applied at startup (`lifecycle.py`). The engine batches
writes and calls :meth:`Store.commit` per batch; interleaved API writes take the lock and commit
their own transaction.
"""

from __future__ import annotations

import asyncio

from netcorenoc.store.access.audit_log import AuditLogMixin
from netcorenoc.store.access.auth import AuthMixin
from netcorenoc.store.access.governance import GovernanceMixin
from netcorenoc.store.access.people import PeopleMixin
from netcorenoc.store.access.recovery import RecoveryMixin
from netcorenoc.store.access.second_factor import SecondFactorMixin
from netcorenoc.store.access.sso import SsoMixin
from netcorenoc.store.access.sso_groups import SsoGroupMixin
from netcorenoc.store.core.base import StoreBase
from netcorenoc.store.core.db import OPEN_ERRORS, STORAGE_ERRORS, Database, OutOfRangeError
from netcorenoc.store.core.keyring import KeyringMixin
from netcorenoc.store.core.lifecycle import (
    LifecycleMixin,
    MissingSchemaError,
    PendingMigrationsError,
    StoreRefusedError,
)
from netcorenoc.store.core.sealing import SealingMixin
from netcorenoc.store.core.standby import StandbyMixin
from netcorenoc.store.core.types import (
    MAX_SCOPE_PARAMS,
    MIGRATIONS_DIR,
    TOUCH_INTERVAL_S,
    EdgeRow,
    FeedbackResult,
    IngestResult,
)
from netcorenoc.store.learning.autonomy import AutonomyMixin
from netcorenoc.store.learning.dataset import (
    MAX_CLIENT_MEMBERS,
    DatasetMixin,
)
from netcorenoc.store.learning.decider import DeciderMixin
from netcorenoc.store.learning.feedback import FeedbackMixin
from netcorenoc.store.learning.league import LeagueMixin
from netcorenoc.store.learning.learned import LearnedMixin
from netcorenoc.store.learning.promotion import PromotionMixin
from netcorenoc.store.learning.scoring_config import ScoringConfigMixin
from netcorenoc.store.learning.seal import SealMixin
from netcorenoc.store.learning.shadow import ShadowMixin
from netcorenoc.store.maintenance.compiled import MaintenanceCompileMixin
from netcorenoc.store.maintenance.ledger import MaintenanceLedgerMixin
from netcorenoc.store.maintenance.reads import MaintenanceReadMixin
from netcorenoc.store.maintenance.windows import MaintenanceWindowMixin
from netcorenoc.store.network.access import AccessMixin
from netcorenoc.store.network.brokers import BrokerMixin
from netcorenoc.store.network.catalogue_reads import CatalogueReadMixin
from netcorenoc.store.network.class_rules import ClassRuleMixin
from netcorenoc.store.network.devices import DeviceMixin
from netcorenoc.store.network.entities import EntityMixin
from netcorenoc.store.network.inventory import InventoryMixin
from netcorenoc.store.network.organizations import OrganizationMixin
from netcorenoc.store.network.ports import PortsMixin
from netcorenoc.store.network.reach import ReachMixin
from netcorenoc.store.network.syslog import SyslogMixin
from netcorenoc.store.network.timeline_models import TimelineMixin
from netcorenoc.store.network.wiring import WiringMixin
from netcorenoc.store.noc.access import NocAccessMixin
from netcorenoc.store.noc.agents import NocAgentMixin
from netcorenoc.store.noc.cases import NocCaseMixin
from netcorenoc.store.noc.circuits import NocCircuitMixin
from netcorenoc.store.noc.customers import NocCustomerMixin
from netcorenoc.store.noc.evidence import NocEvidenceMixin
from netcorenoc.store.noc.feed import NocFeedMixin
from netcorenoc.store.noc.hearing import NocHearingMixin
from netcorenoc.store.noc.impact import NocImpactMixin
from netcorenoc.store.noc.keeping import NocKeepingMixin
from netcorenoc.store.noc.mail import NocMailMixin
from netcorenoc.store.noc.outages import OutageMixin
from netcorenoc.store.noc.overview import NocOverviewMixin
from netcorenoc.store.noc.playbooks import NocPlaybookMixin
from netcorenoc.store.noc.priority import NocPriorityMixin
from netcorenoc.store.noc.routing import NocRoutingMixin
from netcorenoc.store.noc.vault import NocVaultMixin
from netcorenoc.store.plugins.outbox import OutboxMixin
from netcorenoc.store.plugins.plugins import PluginMixin
from netcorenoc.store.plugins.stock import StockMixin
from netcorenoc.store.plugins.tickets import TicketMixin
from netcorenoc.store.situations.alarms import AlarmMixin
from netcorenoc.store.situations.batch_writes import BatchWriteMixin, LinkRow
from netcorenoc.store.situations.idle import IdleMixin
from netcorenoc.store.situations.occurrences import OccurrenceMixin
from netcorenoc.store.situations.proposals import ProposalMixin
from netcorenoc.store.situations.read_models import ReadModelsMixin
from netcorenoc.store.situations.restructure import RestructureMixin
from netcorenoc.store.situations.situation_reads import SituationReadsMixin
from netcorenoc.store.situations.state_clears import StateClearMixin
from netcorenoc.store.upkeep.attention import AttentionMixin
from netcorenoc.store.upkeep.availability import AvailabilityMixin
from netcorenoc.store.upkeep.host_samples import HostSampleMixin
from netcorenoc.store.upkeep.ingest_gaps import IngestGapMixin
from netcorenoc.store.upkeep.retention import RetentionMixin

__all__ = [
    "MAX_CLIENT_MEMBERS",
    "MAX_SCOPE_PARAMS",
    "MIGRATIONS_DIR",
    "OPEN_ERRORS",
    "STORAGE_ERRORS",
    "TOUCH_INTERVAL_S",
    "EdgeRow",
    "FeedbackResult",
    "IngestResult",
    "LinkRow",
    "MissingSchemaError",
    "OutOfRangeError",
    "PendingMigrationsError",
    "Store",
    "StoreBase",
    "StoreRefusedError",
]


class Store(
    # The NOC plane: the credential vault and who may hold it, cases and their feed (ADRs
    # #455-#461). Plain `StoreBase` mixins that override nothing.
    NocVaultMixin,
    NocAccessMixin,
    NocCaseMixin,
    NocPriorityMixin,
    NocHearingMixin,
    NocOverviewMixin,
    NocFeedMixin,
    NocEvidenceMixin,
    NocImpactMixin,
    NocKeepingMixin,
    NocPlaybookMixin,
    NocAgentMixin,
    NocRoutingMixin,
    NocCustomerMixin,
    NocCircuitMixin,
    OutageMixin,  # ADR #587
    # ADR #481: each customer's mailbox and the messages sent to it or read from it.
    NocMailMixin,
    # ADR #579: each customer's plugins, and the outbox that tells them. `PluginMixin` first: the
    # outbox reads what a plugin remembers through it.
    PluginMixin,
    OutboxMixin,
    # ADR #584: a case's ticket in its customer's own desk.
    TicketMixin,
    StockMixin,
    AutonomyMixin,
    # ADR #494: the networks this appliance monitors and how their traps reach it.
    BrokerMixin,
    # ADRs #605, #608: whether each element answers when it is asked, and who is wired to whom.
    ReachMixin,
    SyslogMixin,
    WiringMixin,
    AccessMixin,
    PortsMixin,
    # ADR #540: backups and drills as run, the availability thresholds, the server's role.
    AvailabilityMixin,
    # v0.27.0: the league's decisions and pin, and pending proposals (ADRs #425, #428). Plain
    # `StoreBase` mixins that override nothing.
    LeagueMixin,
    ProposalMixin,
    DeciderMixin,
    PromotionMixin,
    SealMixin,
    SealingMixin,
    ShadowMixin,
    DatasetMixin,
    RetentionMixin,
    AuditLogMixin,
    # v0.25.0: a display name and a photo per account (ADR #401, #402). Plain `StoreBase`.
    PeopleMixin,
    # v0.30.0: a person's recovery address and the single-use reset links (ADR #445).
    RecoveryMixin,
    # ADR #482: each person's authenticator, recovery codes and the sign-in's second step.
    SecondFactorMixin,
    SsoMixin,
    SsoGroupMixin,
    AuthMixin,
    ScoringConfigMixin,
    IngestGapMixin,
    StateClearMixin,
    EntityMixin,
    InventoryMixin,
    CatalogueReadMixin,
    ReadModelsMixin,
    ClassRuleMixin,
    # v0.20.0. The timeline's two reads and their shared scope builder, off
    # `ReadModelsMixin` at the 400-line guard. A plain `StoreBase` mixin: it overrides no
    # name and nothing overrides it, so its position here is only readability.
    TimelineMixin,
    HostSampleMixin,
    AttentionMixin,
    SituationReadsMixin,
    GovernanceMixin,
    FeedbackMixin,
    # v0.16.0. `RestructureMixin` inherits `SituationMixin`, which inherits `SituationEventMixin`
    # — the third sibling-inheritance edge in this package (DECISIONS #88). Listed most-derived
    # first so the MRO resolves each name to the real method rather than to a base that does not
    # have it.
    RestructureMixin,
    # v0.16.2. The idle predicate and the two queries that partition on it (DECISIONS #274). Below
    # `RestructureMixin` because nothing in it overrides a name; it is four methods and two SQL
    # fragments over `StoreBase`, and it is a sibling rather than a base of `SituationMixin` so the
    # lifecycle writes and the population reads stay separable.
    IdleMixin,
    # The engine batch's two per-activation writes without their per-call cost (ADR #448). Plain
    # `StoreBase`; it overrides nothing.
    BatchWriteMixin,
    # v0.28.0: an alarm's occurrences — when a repeat starts a new one, when one with no clear
    # ends (ADRs #431, #433). Plain `StoreBase`; it overrides nothing.
    OccurrenceMixin,
    # ADR #542: a standby's spool handed to the leader, and each process on the schema. Plain
    # `StoreBase`; it overrides nothing.
    StandbyMixin,
    # ADR #544: what a key rotation reads and rewrites — plain `StoreBase` statements.
    KeyringMixin,
    # v0.21.0, the maintenance window. Four mixins on the seam this package already uses: the
    # writes and the state machine, the projections, the state ledger, and the organization an
    # element and a window belong to. `MaintenanceLedgerMixin` is listed above `AlarmMixin`
    # because it calls `entity_level0`, which `DeviceMixin` owns — the same sibling-resolution
    # rule the three existing inheritance edges follow, and the reason this list is ordered
    # most-derived first rather than alphabetically.
    MaintenanceWindowMixin,
    MaintenanceCompileMixin,
    MaintenanceReadMixin,
    MaintenanceLedgerMixin,
    OrganizationMixin,
    LearnedMixin,
    AlarmMixin,
    DeviceMixin,
    LifecycleMixin,
    StoreBase,
):
    def __init__(
        self,
        dsn: str,
        *,
        schema: str = "netcorenoc",
        readers: int = 4,
        statement_cache_size: int = 1024,
        exclusive: bool = True,
        create: bool = True,
        owner_dsn: str | None = None,
        grant_to: str | None = None,
        connect_timeout_s: float = 10.0,
        tcp_user_timeout_s: float = 30.0,
        fence_s: float = 0.0,
    ) -> None:
        """A store for the PostgreSQL database at ``dsn``, in ``schema`` (ADR #452).

        ``readers`` is the size of the pool API reads run on (`reading()`); ``statement_cache_size``
        is asyncpg's per-connection prepared-statement cache (``0`` disables it; a pooler in
        transaction mode is unsupported regardless — the instance lock is a session lock);
        ``exclusive`` refuses a second appliance
        against the same schema; ``create=False`` refuses a schema that is not there instead of
        creating it (the CLI's tools, which must never read an empty history as the real one).
        ``owner_dsn`` is the schema owner's, when ``dsn`` names a runtime role that is not: the
        migrations run as the owner, who then grants the runtime role its privileges;
        ``grant_to`` names one more role to grant them to (``db migrate``, ADR #453).
        ``connect_timeout_s`` is each host's, and ``tcp_user_timeout_s`` how long a silent server
        is waited for before its connection is given up (ADR #540, `failover.py`).
        ``fence_s`` (exclusive stores only; ``0`` never) is how long the server lets the writer's
        session sit silent before it ends it, and the instance lock with it: a leader whose node
        froze still answers TCP keepalives from its kernel, and held the lock for good (ADR #542).
        """
        self._db = Database(
            dsn,
            schema=schema,
            readers=readers,
            statement_cache_size=statement_cache_size,
            connect_timeout_s=connect_timeout_s,
            tcp_user_timeout_s=tcp_user_timeout_s,
            fence_s=fence_s if exclusive else 0.0,
        )
        self._exclusive = exclusive
        self._create = create
        self._owner_dsn = owner_dsn
        self._grant_to = grant_to
        self._guard: asyncio.Task[None] | None = None  # `Follower.guard`, the appliance's (#540)
        self.standby = None  # ADR #542: set by the runner when NETCORENOC_STANDBY=1
        self.led_since: float | None = None
        self.instance_lost = False
        # Whether the role this store runs as owns its schema (ADR #453): set by `open()`.
        self.owns_schema = True
        self._ne_ids: dict[tuple[int, str], int] = {}  # (broker, address) -> element (ADR #494)
        self._entity0_ids: dict[int, int] = {}  # ne id -> its level-0 entity id
        self._entity_ids: dict[tuple[int, str], int] = {}  # (ne id, key) -> promoted entity id
        self._class_ids: dict[str, int] = {}
        self._touched: dict[tuple[str, int], float] = {}
        # Non-fatal findings from the startup checks (F11): surfaced through operator_warnings(),
        # never a crash — a NOC trap sink must keep ingesting.
        self.integrity_warnings: list[str] = []
        # One writer, many tasks: see `StoreBase.lock`. The engine takes it per batch; API writes
        # take it per request; API reads run on a reader without it.
        self.lock = asyncio.Lock()
