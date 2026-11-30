# Omnimics UML

Diagrams 1–3 cover the core model (pipeline era). Diagrams 4–6 add the architecture, recruitment (claims, bids, blind comparisons) and the automatic checks. The methods listed are the main actions. Each maps to a manager method (e.g. `Translation.advance()` → `PipelineManager.advance`). `Session` and the planned shop tables are left out.

## 1. Comics and translation

```mermaid
classDiagram
  direction TB
  class Series {
    +int id
    +str title
    +str genre
    +SeriesStatus status
    +bool allow_fan_works
    +bool accept_translations
    +createEpisode(pages)
    +update(status)
  }
  class Episode {
    +int id
    +int number
    +str title
    +startTranslation(lang, team)
  }
  class Page {
    +int id
    +int position
    +str image_url
  }
  class Translation {
    +int id
    +Stage stage
    +TrStatus status
    +str review_note
    +advance(skip)
    +sendBack(stage)
    +review(approve, note)
  }
  class TranslationTask {
    +Stage stage
    +bool skipped
    +datetime done_at
    +assign(user)
  }
  class TranslationBlock {
    +float x, y, w, h
    +str text
    +float font_size
  }
  class TranslationPage {
    +str image_url
  }
  class Language {
    +str code
    +str name
  }
  class Stage {
    <<enumeration>>
    clean
    translate
    typeset
    proofread
    qc
  }
  Series "1" *-- "*" Episode
  Episode "1" *-- "*" Page
  Series "0..1" o-- "*" Series : fan works
  Episode "1" *-- "*" Translation
  Translation "1" *-- "5" TranslationTask
  Translation "1" *-- "*" TranslationBlock
  Translation "1" *-- "*" TranslationPage
  TranslationBlock "*" --> "1" Page : covers
  TranslationPage "*" --> "1" Page : cleaned copy of
  Series "*" --> "1" Language : original
  Translation "*" --> "1" Language : target
  Translation ..> Stage
```

- `SeriesStatus`: ongoing, completed, hiatus, dropped, removed (moderators only)
- `TrStatus`: draft, submitted, approved, rejected
- Block positions are percentages of the page, so they stay correct at any screen size.

## 2. Users, teams and moderation

```mermaid
classDiagram
  direction TB
  class User {
    +int id
    +str username
    +str email
    +SiteRole site_role
    +AccountStatus account_status
    +str preferred_lang
    +bool is_private
    +login()
    +updateSettings()
    +deactivate()
  }
  class Team {
    +int id
    +str name
    +str status
    +addMember(user)
    +removeMember(user)
  }
  class TeamMember {
    +str role
  }
  class SeriesCredit {
    +CreditRole role
  }
  class Series {
    +int id
    +str title
  }
  class Translation {
    +int id
  }
  class TranslationTask {
    +Stage stage
  }
  class Comment {
    +str body
  }
  class Follow
  class Like
  class ReadingProgress
  class Log {
    +str event_type
    +str details
    +str ip_address
  }
  class SiteRole {
    <<enumeration>>
    reader
    moderator
    admin
  }
  class AccountStatus {
    <<enumeration>>
    active
    deactivated
    suspended
    banned
  }
  User "1" --> "*" Series : creates
  User "1" -- "*" SeriesCredit
  SeriesCredit "*" -- "1" Series
  User "1" --> "*" Team : owns
  User "1" -- "*" TeamMember
  TeamMember "*" -- "1" Team
  User "1" --> "*" Translation : leads
  Team "0..1" --> "*" Translation : credited on
  User "0..1" --> "*" TranslationTask : assigned to
  User "1" --> "*" Comment
  User "1" --> "*" Follow
  User "1" --> "*" Like
  User "1" --> "*" ReadingProgress
  User "0..1" --> "*" Log : performed
  User ..> SiteRole
  User ..> AccountStatus
```

- `CreditRole`: author, artist, publisher
- `TeamMember.role`: owner or member
- `SeriesCredit` and `TeamMember` are many-to-many link tables: one user can be on many teams and credited on many series.

## 3. Translation state machine

```mermaid
stateDiagram-v2
  direction TB
  [*] --> InProgress : startTranslation()
  state InProgress {
    direction LR
    Clean --> Translate : done / skip
    Translate --> Typeset : done
    Typeset --> Proofread : done
    Proofread --> QC : done
    QC --> Proofread : sendBack()
    QC --> Translate : sendBack()
  }
  InProgress --> Submitted : QC passed
  Submitted --> Approved : creator approves
  Submitted --> Rejected : creator rejects
  Rejected --> InProgress : reopens at Proofread
  Approved --> [*]
  note right of Approved : only approved translations reach readers
```

QC can send work back to any earlier stage. The diagram shows two of those transitions to keep it readable. Only the current stage's assignee or a lead (the person who started the translation, or the team owner) can move it forward.


## 4. Architecture: managers and plug-in interfaces

Same pattern as Smart Grocer: every manager talks to storage through the `DataStorage` interface, and the automatic checks plug in through `TranslationCheck` (like the meal rules). Arrows show which manager uses which.

```mermaid
classDiagram
  direction TB
  class DataStorage {
    <<interface>>
    +execute(sql, params) int
    +query_all(sql, params) list
    +query_one(sql, params) dict
    +commit()
    +rollback()
  }
  class DBStorage
  DataStorage <|.. DBStorage
  class AccountManager {
    +login() / register()
    +dashboard(actor)
    +update_settings(actor, data)
  }
  class SeriesManager {
    +create() / update()
    +create_episode(files)
  }
  class ReaderManager {
    +episode(actor, id, lang)
  }
  class TeamManager {
    +role_of(team, user)
  }
  class ClaimManager {
    +live_claim(series, lang)
    +progress(claim)
    +set_status() / set_schedule()
  }
  class PipelineManager {
    +start() / advance() / send_back()
    +review(approve, note)
    +add_submit_gate(gate)
  }
  class QualityManager {
    +run(actor, tid, measurements)
    +verdict(flag, verdict, note)
    +trust_table()
  }
  class ComparisonManager {
    +next_prompt(actor, call)
    +answer(actor, prompt, choice)
    +scores(call)
  }
  class BiddingManager {
    +open_call() / submit_bid()
    +award(actor, call, bids)
  }
  class RatingManager {
    +rate() / summary()
  }
  class ModerationManager {
    +set_user() / claims_overview()
  }
  class TranslationCheck {
    <<interface>>
    +code
    +explanation
    +run(ctx) list~Finding~
  }
  class OverflowCheck
  class UntranslatedCheck
  class GlossaryCheck
  class ArtChangedCheck
  class TinyTextCheck
  class PageWithoutTextCheck
  TranslationCheck <|.. OverflowCheck
  TranslationCheck <|.. UntranslatedCheck
  TranslationCheck <|.. GlossaryCheck
  TranslationCheck <|.. ArtChangedCheck
  TranslationCheck <|.. TinyTextCheck
  TranslationCheck <|.. PageWithoutTextCheck
  QualityManager o-- "6" TranslationCheck
  PipelineManager --> ClaimManager
  PipelineManager --> TeamManager
  QualityManager --> PipelineManager : submit gate
  RatingManager --> PipelineManager
  ComparisonManager --> TeamManager
  BiddingManager --> PipelineManager
  BiddingManager --> ComparisonManager
  BiddingManager --> ClaimManager
  ModerationManager --> ClaimManager
  ModerationManager --> RatingManager
  AccountManager ..> DataStorage
  PipelineManager ..> DataStorage
```

## 5. Recruitment and quality data

```mermaid
classDiagram
  direction TB
  class Series {
    +str original_lang
    +bool accept_translations
  }
  class RecruitmentCall {
    +str lang
    +Mode mode
    +CallStatus status
  }
  class Bid {
    +str roles
    +str rate
    +bool allow_decoys
    +BidStatus status
  }
  class ComparisonPrompt {
    +str decoy_side
    +str choice
    +float weight
    +bool self_vote
    +bool coin_awarded
  }
  class Claim {
    +str lang
    +ClaimStatus status
    +int trial_left
    +int release_every_days
  }
  class ClaimMember {
    +str stage
  }
  class Translation {
    +Stage stage
    +TrStatus status
    +bool is_sample
    +datetime blocks_saved_at
    +datetime checks_run_at
  }
  class CheckFlag {
    +str check_code
    +str severity
    +json evidence
    +FlagStatus status
    +str verdict_note
  }
  class GlossaryTerm {
    +str source_term
    +str translation
    +str wrong_variants
  }
  class TranslationRating {
    +int stars
    +str tags
    +bool is_crew
  }
  class User {
    +float vote_weight
    +int coins
  }
  class CoinLedger {
    +int amount
    +str reason
  }
  Series "1" *-- "*" RecruitmentCall
  RecruitmentCall "1" *-- "*" Bid
  Bid "*" --> "1" Translation : sample
  Bid "*" --> "1" User : bidder
  RecruitmentCall "1" *-- "*" ComparisonPrompt
  ComparisonPrompt "*" --> "2" Bid : A and B
  ComparisonPrompt "*" --> "1" User : voter
  RecruitmentCall "0..1" --> "0..1" Claim : awarded as
  Series "1" *-- "*" Claim
  Claim "1" *-- "*" ClaimMember
  ClaimMember "*" --> "1" User
  Claim "1" --> "*" Translation : crew's work
  Translation "1" *-- "*" CheckFlag
  Series "1" *-- "*" GlossaryTerm
  Translation "1" *-- "*" TranslationRating
  User "1" *-- "*" CoinLedger
```

- A decoy prompt points at the same bid on both sides; `decoy_side` says which side shows the ruined copy.
- `ClaimMember.stage` is `all` for team claims, or the one stage an individual was hired for.

## 6. Claim, bid and check-flag life cycles

```mermaid
stateDiagram-v2
  direction TB
  state "Claim" as ClaimLife {
    [*] --> Trial : creator awards bid(s)
    Trial --> Active : 3rd episode approved
    Active --> Probation : creator or mods
    Trial --> Probation : creator or mods
    Probation --> Active : creator lifts it
    Probation --> Revoked : mods only
    Active --> Released : creator releases
    Probation --> Released : creator releases
    Released --> [*] : language opens again
    Revoked --> [*]
  }
  state "Bid" as BidLife {
    [*] --> Pending : bid with sample
    Pending --> Pending : bid again (updates)
    Pending --> Won : awarded
    Pending --> Lost : another bid won / call cancelled
    Pending --> Withdrawn : bidder withdraws
  }
  state "Check flag" as FlagLife {
    [*] --> Open : check finds a problem
    Open --> Confirmed : real problem
    Open --> FalseAlarm : false alarm + reason
    Open --> Fixed : gone on next run
    Confirmed --> Fixed : gone on next run
    Fixed --> Open : comes back
  }
```

Moderators can also move a claim to any state (e.g. back to trial).
