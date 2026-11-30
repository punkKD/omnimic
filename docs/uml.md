# Omnimics UML

These diagrams match `Data/schema.sql` as of the translation pipeline change (claims and bidding came later). The methods listed are the main actions. Each maps to a manager method (e.g. `Translation.advance()` → `PipelineManager.advance`). `Session` and the planned shop tables are left out.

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
