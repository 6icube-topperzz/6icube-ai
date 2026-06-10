# 6icube-ai — FULL AI SERVICE DATA LINEAGE
## Every AI service · Which T-series · Reads · Writes · Model
## June 10, 2026

---

## HOW TO READ THIS DOCUMENT

```
SERVICE:   endpoint name
T-SERIES:  which migration introduced the tables
TRIGGER:   what user action or job calls this
READS:     DB tables + fields consumed
WRITES:    DB tables + fields produced
MODEL:     which AI model handles this
PRIORITY:  P1 (Topperzz launch) · P2 (next) · P3 (future)
```

---

## SECTION A — CMI ENGINE (Cognitive Mastery Index)

CMI is the central intelligence metric in Topperzz.
Computed continuously from multiple signals.
Drives: study plan · tutor mode · interventions · parent reports.

---

### A1 · /cmi/compute-delta

```
WHAT:     Compute CMI change after each learning event
T-SERIES: T08a (tutor_mode_config, tutor_accuracy_log)
          T08b (readiness_scores, dcaero_evaluation_log)
          T09  (study_plan_items, doubt_sessions)
          T13  (student_reading_progress, student_engagement_stats)

TRIGGER:  After every: assessment · doubt session · reading completion ·
          study plan item completed

READS:
  dcaero_evaluation_log       → dimension scores per concept
  readiness_scores            → current overall_readiness per concept
  study_plan_items            → completion status, time spent
  doubt_sessions              → resolution_rate, concepts covered
  student_reading_progress    → completion_pct, time_spent_seconds
  student_engagement_stats    → streak, total_time_read
  topic_assessment_assignments → assessment results
  tutor_accuracy_log          → tutor effectiveness scores
  concept_prerequisites       → concept dependency graph
  class_risk_flags            → existing risk flags for context

COMPUTES:
  cmi_delta = weighted_formula(
    dcaero_avg,           weight: 0.35
    readiness_trend,      weight: 0.25
    plan_adherence,       weight: 0.15
    engagement_depth,     weight: 0.15
    doubt_resolution,     weight: 0.10
  )
  cmi_layer = floor(cumulative_cmi / layer_threshold)

WRITES:
  concept_mastery_index       → cmi_delta, new_layer, computed_at
  student_academic_class      → UPDATE avg_cmi_layer
  class_performance_snapshot  → UPDATE avg_cmi_layer (JOB 3)

MODEL:    Algorithmic (no LLM · pure math)
PRIORITY: P1
```

---

### A2 · /cmi/trajectory

```
WHAT:     Predict CMI progression over next 30/60/90 days
T-SERIES: T08a · T09 · T10
TRIGGER:  Weekly (JOB 2 rebalancer) · On-demand (teacher/parent)

READS:
  concept_mastery_index       → cmi history (last 90 days)
  study_plan_items            → planned completion dates
  student_academic_class      → exam_date, current_grade
  exam_syllabus_map (T12)     → exam pressure by date
  student_engagement_stats    → trend signals

COMPUTES:
  projected_cmi_at_exam_date
  confidence_interval (low/high)
  concepts_at_risk (will not reach readiness by exam)
  milestone_dates (when student reaches each CMI layer)

WRITES:
  study_plans                 → UPDATE projected_completion
  nestham_followup_queue      → alert if projection below threshold

MODEL:    Groq Llama 3.1-70B (reasoning about trajectory)
PRIORITY: P1
```

---

### A3 · /cmi/radar-data

```
WHAT:     Generate CMI multi-dimension radar chart data
T-SERIES: T08a · T08b
TRIGGER:  Student dashboard load · Parent report (T11) · Teacher view

READS:
  dcaero_evaluation_log       → D,C,A,E,R,O per concept per student
  readiness_scores            → overall per concept
  concept_mastery_index       → layer per concept
  student_academic_class      → grade, subjects

COMPUTES:
  radar_data = {
    depth_of_understanding:    avg DCAERO-D across concepts,
    critical_thinking:         avg DCAERO-C,
    application_skill:         avg DCAERO-A,
    engagement_quality:        avg DCAERO-E,
    retention_rate:            avg DCAERO-R,
    originality_index:         avg DCAERO-O,
    overall_cmi:               weighted composite
  }

WRITES:
  No DB write (computed on-demand · returned to UI)
  parent_weekly_report        → embedded radar_data jsonb

MODEL:    Algorithmic
PRIORITY: P1
```

---

## SECTION B — DCAERO ENGINE

---

### B1 · /dcaero/score

```
WHAT:     Evaluate student response on 6 DCAERO dimensions
T-SERIES: T08a (dcaero_dimension_config, tutor_mode_config)
          T08b (dcaero_evaluation_log, readiness_scores)
TRIGGER:  After each assessment response · After tutor session

READS:
  dcaero_dimension_config     → rubrics per dimension
  topic_assessment_assignments → question + expected_answer
  tutor_accuracy_log          → historical accuracy for calibration
  concept_prerequisites       → prerequisite concepts for context
  student_tts_preferences (T13) → language preference for response

INPUT:
  student_id, concept_id, question_id
  student_response (text or audio transcript)
  assessment_type (strength_confirmation | weakness_probe)

COMPUTES:
  D_score: depth (0-1) - surface vs conceptual understanding
  C_score: critical thinking (0-1) - analysis quality
  A_score: application (0-1) - real-world transfer
  E_score: engagement (0-1) - quality of interaction
  R_score: retention (0-1) - compared to previous attempts
  O_score: originality (0-1) - novel connections made
  overall_readiness = weighted_avg(D,C,A,E,R,O)

WRITES:
  dcaero_evaluation_log       → all 6 dimension scores
  readiness_scores            → overall_readiness update
  tutor_accuracy_log          → prompt_effectiveness feedback
  concept_mastery_index       → triggers A1 delta computation

MODEL:    Groq Llama 3.1-70B (structured JSON output · 6 scores)
PROMPT:   Dimension-specific rubric injected per call
PRIORITY: P1
```

---

### B2 · /dcaero/calibrate

```
WHAT:     Self-improve tutor prompts based on accuracy patterns
T-SERIES: T08a (tutor_accuracy_log, tutor_accuracy_scores)
TRIGGER:  After 10+ evaluations of same concept+mode combination

READS:
  tutor_accuracy_log          → prompt_id, accuracy_score history
  tutor_accuracy_scores       → aggregated per mode per concept
  tutor_mode_config           → current prompt templates
  dcaero_evaluation_log       → dimension scores for pattern analysis

COMPUTES:
  which dimensions consistently low → prompt weakness identified
  prompt_improvement_suggestion
  calibration_delta per dimension

WRITES:
  tutor_accuracy_scores       → UPDATE calibration_notes
  tutor_mode_config           → PROPOSE prompt update (admin approves)

MODEL:    Groq Llama 3.1-70B (meta-reasoning about prompts)
PRIORITY: P2
```

---

## SECTION C — AI TUTOR ENGINE (17 MODES)

Each mode changes response style. Same model, different system prompts.

---

### C1 · /tutor/session (handles all 17 modes)

```
WHAT:     Generate AI tutor response in specific mode
T-SERIES: T08a (tutor_mode_config · 17 modes frozen)
          T09  (doubt_sessions, student_tutor_preferences T13)
TRIGGER:  Student sends message in tutor session

READS:
  tutor_mode_config           → mode_id, system_prompt, interaction_style
  student_tutor_preferences (T13) → preferred_mode_id, voice_preferred
  study_plan_items (T09)      → current concept, difficulty context
  readiness_scores (T08b)     → current readiness (adjust explanation depth)
  dcaero_evaluation_log       → weak dimensions (personalize focus)
  doubt_sessions (T09)        → session history (last 10 exchanges)
  student_tts_preferences (T13) → language preference
  student_academic_class      → grade level (calibrate complexity)
  concept_mastery_index       → CMI layer (adjust mode difficulty)

MODE-SPECIFIC BEHAVIOR:
  Mode 1  SOCRATIC:     Only questions. Never give answer directly.
                        READ: socratic_question_bank for concept
  Mode 2  DIRECT:       Clear explanation + example. Reading level adapted.
  Mode 3  ANALOGY:      Must use 2+ analogies. READ: analogy_bank if exists
  Mode 4  STORY:        Wrap concept in narrative (Indian scientist context)
                        WRITE: triggers /creator/story if new story needed
  Mode 5  PROBLEM-BASED: Real-world problem first. Concept emerges from solution.
  Mode 6  CHALLENGE:    Advanced questions. Frustration management language.
                        TRIGGER: study_plan_items.stubborn_concept_flag = true
  Mode 7  VISUAL:       Describe what a diagram/animation would look like.
                        OUTPUT: {description, ascii_diagram?, concept_map_ref}
  Mode 8  GAMIFICATION: Points, streaks, challenges. Game language.
                        WRITE: student_milestones (T13) when milestone earned
  Mode 9  COLLABORATIVE: Simulate peer discussion. Role-play another student.
  Mode 10 DEBATE:       Present both sides. Student must choose and defend.
  Mode 11 EXAM PRACTICE: Strict exam format. No hints. Timed pressure.
                        READ: exam_syllabus_map (T12) for exam patterns
  Mode 12 SPEED ROUND:  30-second answers. Rapid fire. Build fluency.
  Mode 13 DEEP DIVE:    Exhaustive. Connect to all related concepts.
                        READ: concept_prerequisites (full graph traversal)
  Mode 14 EMOTIONAL:    Detect frustration. Encouragement first.
                        READ: class_risk_flags (T10) for context
  Mode 15 PARENT EXPLAIN: Non-technical. Parent-friendly language.
                        WRITE: triggers parent_notifications (T11)
  Mode 16 REGIONAL:     100% regional language (no English).
                        MODEL: AI4Bharat IndicTrans2 post-process
  Mode 17 BILINGUAL:    TanHingLish code-switching (natural mixing)
                        MODEL: Sarvam (native TanHingLish support)

WRITES:
  doubt_sessions              → session_history update, resolution_status
  tutor_accuracy_log          → prompt_id, response quality signal
  student_engagement_stats    → UPDATE last_activity_date, time_spent
  student_tutor_preferences   → UPDATE last_mode_used_id, mode_history

MODEL:    Groq Llama 3.1-70B (modes 1-15)
          Sarvam (mode 17 · TanHingLish)
          AI4Bharat (mode 16 · pure regional)
STATE:    Upstash Redis · key: session:{student_id}:{concept_id}
          TTL: voice=5min · text=30min
PRIORITY: P1
```

---

### C2 · /tutor/voice-session

```
WHAT:     Full voice-in voice-out tutor session
T-SERIES: T08a · T09 · T13
TRIGGER:  Student enables voice mode in tutor

PIPELINE:
  1. Audio in → /stt/transcribe (Sarvam STT)
  2. Transcript → /tutor/session (Groq LLM per mode)
  3. Response text → /tts/synthesize (Sarvam TTS)
  4. Audio out → stream to student

READS: (same as C1 plus)
  student_tts_preferences (T13) → language, speed, voice_type
  student_content_access_context (T13) → language preference

WRITES: (same as C1 plus)
  student_reading_progress (T13) → tts_playback_position_seconds

MODEL:    Sarvam STT → Groq → Sarvam TTS
LATENCY:  Target <2 seconds end-to-end
PRIORITY: P1
```

---

## SECTION D — STUDY PLANNING ENGINE

---

### D1 · /study-plan/generate

```
WHAT:     Generate complete adaptive study plan for student
T-SERIES: T09 (study_plans, study_plan_items)
          T08b (readiness_scores) · T12 (exam_syllabus_map)
TRIGGER:  Student activates plan · JOB 1 (study-plan-trigger)

READS:
  student_academic_class      → grade, board, subjects, exam_date
  readiness_scores            → current readiness per concept
  concept_mastery_index       → CMI layer per concept
  exam_syllabus_map (T12)     → exam relevance + weightage per concept
  concept_prerequisites       → dependency order
  student_content_access_context (T13) → normal_academic vs exam_prep
  user_subscriptions (T10)    → plan_tier (basic vs premium plan depth)
  student_tts_preferences (T13) → preferred language
  student_engagement_stats (T13) → daily_study_hours estimate

COMPUTES:
  topic_priority_score = (1 - readiness) × exam_weightage × urgency_factor
  daily_allocation = available_hours / (days_to_exam × subjects)
  study_plan_items in priority order
  mode_recommendation per concept based on readiness

WRITES:
  study_plans                 → new plan record
  study_plan_items            → all items with scheduled_date, mode_id
  nestham_followup_queue      → welcome message for new plan

MODEL:    Groq Llama 3.1-70B
PRIORITY: P1
```

---

### D2 · /study-plan/rebalance

```
WHAT:     Rebalance plan when student is behind/ahead
T-SERIES: T09 (study_plan_items, study_plans)
TRIGGER:  JOB 2 (plan-rebalancer) · exam_date change

READS:
  study_plan_items            → completed/skipped/overdue
  readiness_scores            → updated readiness
  exam_syllabus_map (T12)     → recalculate priority with new progress
  student_engagement_stats (T13) → actual daily study time

COMPUTES:
  behind_by_days = scheduled_vs_actual gap
  reschedule_items = redistribute remaining items
  drop_low_priority = if severely behind, drop low-weightage items
  intensify_critical = flag critical items for more time

WRITES:
  study_plan_items            → UPDATE scheduled_date, priority
  study_plans                 → UPDATE rebalanced_at, completion_pct
  nestham_followup_queue      → alert student about rebalance

MODEL:    Groq Llama 3.1-70B
PRIORITY: P1
```

---

### D3 · /study-plan/exam-countdown

```
WHAT:     Generate exam-focused countdown plan
T-SERIES: T09 · T12 (exam_syllabus_map) · T13 (student_content_access_context)
TRIGGER:  student_content_access_context.period_type = 'exam_prep'

READS:
  exam_syllabus_map (T12)     → all in-scope concepts, weightages
  readiness_scores            → gaps for exam concepts only
  student_content_access_context → exam_date, exam_type, subjects
  curriculum_gap_analysis (T12) → institution-level weak areas

COMPUTES:
  days_remaining = exam_date - today
  high_priority_gap_list = low readiness × high weightage
  revision_schedule = high_readiness concepts (maintain, don't regress)
  mock_test_schedule = 1 full mock per week in final month

WRITES:
  study_plans                 → plan_type = 'exam_countdown'
  study_plan_items            → exam-focused items
  exam_prep specific followups → nestham_followup_queue

MODEL:    Groq Llama 3.1-70B
PRIORITY: P1
```

---

## SECTION E — ASSESSMENT GENERATION

---

### E1 · /assessment/generate

```
WHAT:     Generate questions for a concept at specific difficulty
T-SERIES: T08a (topic_assessment_assignments, assessment_type_config)
          T10  (teacher_assignments)
TRIGGER:  JOB 8 auto-assign · Teacher manually creates assessment

READS:
  concept_prerequisites       → related concepts for context
  dcaero_dimension_config     → dimension rubrics (for question alignment)
  exam_syllabus_map (T12)     → exam pattern (MCQ %,  long answer %)
  readiness_scores            → current readiness (set difficulty)
  tutor_accuracy_log          → which concepts student struggles with

GENERATES:
  For strength_confirmation:
    questions testing known concepts at advanced level
  For weakness_probe:
    questions targeting specific weak DCAERO dimensions

WRITES:
  topic_assessment_assignments → question_bank_ref, assignment_id
  teacher_assignments (T10)    → if teacher-initiated

MODEL:    Groq Llama 3.1-70B
FORMAT:   JSON {question, options[], correct_answer, explanation,
               dcaero_dimension_targeted, difficulty}
PRIORITY: P1
```

---

### E2 · /assessment/grade-subjective

```
WHAT:     Grade open-ended/essay answers with DCAERO scoring
T-SERIES: T08a · T08b
TRIGGER:  Student submits subjective answer

READS:
  topic_assessment_assignments → question, rubric, expected_concepts
  dcaero_dimension_config     → grading rubrics per dimension
  concept_prerequisites       → expected depth of answer

WRITES:
  dcaero_evaluation_log       → dimension scores
  readiness_scores            → updated readiness

MODEL:    Groq Llama 3.1-70B (structured rubric grading)
PRIORITY: P2
```

---

### E3 · /assessment/feedback

```
WHAT:     Personalized feedback after assessment completion
T-SERIES: T08a · T08b · T09
TRIGGER:  After all questions in assessment answered

READS:
  dcaero_evaluation_log       → just-computed scores
  readiness_scores            → previous vs new readiness
  student_tts_preferences     → preferred language
  tutor_mode_config           → student's preferred mode (for feedback style)

COMPUTES:
  improvement_areas (weak dimensions)
  celebration_message (if improved)
  next_step_recommendation

WRITES:
  nestham_followup_queue      → feedback message
  tutor_accuracy_log          → effectiveness signal

MODEL:    Groq Llama 3.1-70B + IndicTrans2 (if regional)
PRIORITY: P1
```

---

## SECTION F — FACULTY TOOLS

---

### F1 · /lesson-plan/generate

```
WHAT:     Generate structured lesson plan for a chapter/concept
T-SERIES: T10 (lesson_plans, period_plans)
TRIGGER:  Teacher clicks "Generate Lesson Plan" in dashboard

READS:
  chapters                    → chapter_code, learning_objectives
  class_performance_snapshot  → avg_readiness, students_at_risk
  teacher_classrooms          → grade_level, section_code
  syllabus_chapter_allocation → time_allocated_periods
  user_subscriptions          → teacher plan tier (basic vs premium depth)
  concept_prerequisites       → prerequisite concepts to address

GENERATES:
  lesson_plan with:
    learning_objectives (Bloom's taxonomy aligned)
    warm_up_activity (5 min)
    instruction_sections[] (concept + explanation + examples)
    activities[] (individual + group)
    assessment (formative + exit ticket)
    differentiation notes (for at-risk students)
    homework_suggestion

WRITES:
  lesson_plans                → full lesson_plan_data jsonb

MODEL:    Groq Llama 3.1-70B
PRIORITY: P1
```

---

### F2 · /period-plan/generate

```
WHAT:     Generate period-by-period teaching plan for a chapter
T-SERIES: T10 (period_plans, syllabus_chapter_allocation)
TRIGGER:  Teacher clicks "Plan Periods" for chapter

READS:
  syllabus_chapter_allocation → periods_allocated, chapter_concepts
  class_performance_snapshot  → avg_readiness, concept gaps
  teacher_classrooms          → grade_level
  lesson_plans                → if lesson plan exists, use as base
  exam_syllabus_map (T12)     → exam priority of each concept in chapter

GENERATES:
  period_plan[] for each period:
    period_number, concept, teaching_method
    activity, assessment_type, expected_outcome

WRITES:
  period_plans                → period_plan_data jsonb per period

MODEL:    Groq Llama 3.1-70B
PRIORITY: P1
```

---

### F3 · /lesson-plan/differentiate

```
WHAT:     Generate differentiated instruction for same concept
          (different versions for: advanced / on-level / struggling students)
T-SERIES: T10 (lesson_plans, classroom_student_groups T13)
TRIGGER:  Teacher requests differentiation after viewing student groups

READS:
  classroom_student_groups (T13) → group_type (advanced|remedial|standard)
  readiness_scores            → per group avg readiness
  class_risk_flags (T10)      → at-risk students
  lesson_plans                → base lesson to differentiate from

GENERATES:
  version_advanced:   extension activities, deeper questions
  version_on_level:   standard content as planned
  version_struggling: simplified explanations, more scaffolding

WRITES:
  lesson_plans                → differentiation_notes jsonb

MODEL:    Groq Llama 3.1-70B
PRIORITY: P2
```

---

### F4 · /class-risk/analyze

```
WHAT:     Identify at-risk students and suggest interventions
T-SERIES: T10 (class_risk_flags, teacher_interventions)
TRIGGER:  JOB 5 (class-risk-detector · weekly)

READS:
  readiness_scores            → per student per concept
  student_reading_progress (T13) → completion rates
  student_engagement_stats (T13) → streak, last_activity_date
  doubt_sessions              → unresolved doubts count
  study_plan_items            → items overdue
  teacher_classrooms          → classroom students

COMPUTES:
  risk_score per student = weighted(
    readiness_decline,
    engagement_drop,
    plan_adherence,
    doubt_accumulation
  )
  risk_type: academic | engagement | exam_readiness | wellbeing

WRITES:
  class_risk_flags            → new flags with risk_type, severity
  nestham_followup_queue      → alert teacher + student
  teacher_interventions       → suggested intervention text

MODEL:    Algorithmic (risk score) + Groq (intervention text)
PRIORITY: P1
```

---

### F5 · /exit-ticket/generate

```
WHAT:     Quick 3-question check at end of period
T-SERIES: T10 (period_plans, teacher_assignments)
TRIGGER:  Teacher ends period in dashboard

READS:
  period_plans                → concept just taught
  class_performance_snapshot  → readiness context
  exam_syllabus_map (T12)     → exam relevance of concept

GENERATES:
  3 quick questions (1 easy, 1 medium, 1 application)
  Designed for 5-minute completion

WRITES:
  teacher_assignments         → exit_ticket assignment
  triggers assessment flow → E1

MODEL:    Groq Llama 3.1-70B
PRIORITY: P2
```

---

### F6 · /rubric/generate

```
WHAT:     Generate assessment rubric for subjective questions
T-SERIES: T08a (assessment_type_config) · T10 (teacher_assignments)
TRIGGER:  Teacher creates subjective assessment

READS:
  dcaero_dimension_config     → dimension rubrics as starting point
  concept_prerequisites       → expected concepts in answer
  teacher_assignments         → question text, marks

GENERATES:
  rubric with criteria rows × performance levels (4 levels)
  marks allocation per criterion
  exemplar answer for top marks

WRITES:
  teacher_assignments         → rubric_data jsonb

MODEL:    Groq Llama 3.1-70B
PRIORITY: P2
```

---

## SECTION G — PARENT SURFACE

---

### G1 · /parent-report/generate

```
WHAT:     Weekly parent report in simple non-technical language
T-SERIES: T11 (parent_weekly_report)
TRIGGER:  JOB 11 (parent-weekly-report-generator · weekly)

READS:
  class_performance_snapshot  → week's performance metrics
  student_engagement_stats (T13) → reading_streak, total_time
  study_plan_items            → completed this week
  readiness_scores            → improvements this week
  concept_mastery_index       → CMI change
  class_risk_flags            → any active risk flags
  teacher_interventions       → teacher_note_added_by
  parent_student_links (T11)  → relationship, preferred language

GENERATES:
  report_for_parent:
    "What Rohan learned this week" (no jargon)
    "How much time he studied" (gamification framing)
    "What he's good at now" (positive framing)
    "What needs attention" (constructive)
    "What you can do" (parent action items)

WRITES:
  parent_weekly_report        → report_content_html
  parent_notifications        → delivery trigger

MODEL:    Groq Llama 3.1-70B
LANGUAGE: Parent's preferred language (22 Indian languages via IndicTrans2)
PRIORITY: P1
```

---

### G2 · /parent-alert/contextual

```
WHAT:     Generate contextual alert when specific event triggers
T-SERIES: T11 (parent_notifications)
TRIGGER:  Various: risk flag raised · milestone · exam approaching

READS:
  class_risk_flags (T10)      → risk context
  student_milestones (T13)    → achievement context
  study_plans (T09)           → exam proximity
  parent_consent (T11)        → notification_preference
  parent_student_links (T11)  → relationship type (mother/father/guardian)

GENERATES:
  alert_message personalized for parent's relationship to student
  WhatsApp-friendly (short, clear, actionable)
  In parent's preferred language

WRITES:
  parent_notifications        → message_text, delivery_channel
  Triggers: 6icube-notify     → WhatsApp/push/email

MODEL:    Groq Llama 3.1-70B + IndicTrans2
PRIORITY: P1
```

---

## SECTION H — INSTITUTION ANALYTICS

---

### H1 · /institution/gap-analyze

```
WHAT:     Identify institution-wide concept gaps across all students
T-SERIES: T12 (curriculum_gap_analysis)
TRIGGER:  JOB 14 (curriculum-gap-analyzer · weekly)

READS:
  readiness_scores            → ALL students in institution
  student_academic_class      → which institution
  exam_syllabus_map (T12)     → exam relevance per concept
  teacher_classrooms (T10)    → classroom structure

COMPUTES per concept per grade:
  avg_readiness = AVG across all institution students
  gap_severity from thresholds (critical/severe/moderate/mild/none)
  priority_score = (1 - avg_readiness) × exam_relevance
  exam_relevance_score from exam_syllabus_map

WRITES:
  curriculum_gap_analysis     → all gap rows with priority_score

MODEL:    Algorithmic
PRIORITY: P1
```

---

### H2 · /institution/insight

```
WHAT:     Plain language insights from institution analytics
T-SERIES: T12 (institution_performance_snapshot, institution_benchmarking)
TRIGGER:  Institution admin views analytics dashboard

READS:
  institution_performance_snapshot → all metrics
  institution_benchmarking    → percentile ranks
  curriculum_gap_analysis     → top gaps

GENERATES:
  3-5 key insights in plain language:
    "Your Grade 9 Science students are in the 43rd percentile"
    "Algebra is the biggest gap across Grade 8 — 67% of students below threshold"
    "Your completion rates improved 12% this month"
  action_items for each insight

WRITES:
  No DB write (on-demand)

MODEL:    Groq Llama 3.1-70B
PRIORITY: P2
```

---

## SECTION I — CONTENT EXPERIENCE (T13)

---

### I1 · /tts/synthesize

```
WHAT:     Convert text to speech (lesson content, tutor responses)
T-SERIES: T13 (student_tts_preferences, student_reading_progress)
TRIGGER:  Student enables read-aloud · Tutor voice response

READS:
  student_tts_preferences     → language, voice_type, speed_multiplier

INPUT:    text, language, voice_type, speed
OUTPUT:   audio_bytes (MP3)

WRITES:
  student_reading_progress    → UPDATE tts_playback_position_seconds
  creator_ai_usage (T14)      → log credits if creator-initiated

MODEL:    Sarvam TTS (primary · TanHingLish + major Indian)
          AI4Bharat IndicF5 (22 scheduled languages)
PRIORITY: P1
```

---

### I2 · /stt/transcribe

```
WHAT:     Convert speech to text (voice input anywhere in app)
T-SERIES: T13 · T08a (voice doubt sessions)
TRIGGER:  Student presses mic button (FormVoiceInput component)

INPUT:    audio_bytes, language_hint
OUTPUT:   {transcript, confidence, detected_language}

WRITES:
  doubt_sessions              → student message (if voice doubt)
  No write for search (returns to UI directly)

MODEL:    Sarvam STT (TanHingLish)
          faster-whisper (local fallback · multilingual)
PRIORITY: P1
```

---

### I3 · /interests/build

```
WHAT:     Build student interest profile from behavior signals
T-SERIES: T13 (student_content_interests)
          T14 (creator_projects view tracking)
TRIGGER:  JOB 21 (interest-profile-builder · weekly)

READS:
  student_reading_progress    → which chapters read (maps to content_categories)
  student_highlights          → which concepts highlighted (category inference)
  creator_revenue_transactions (T14) → which creator content purchased
  student_academic_class      → academic grade/subjects
  student_content_interests   → existing interests (to update)

COMPUTES:
  For each behavior signal → map to content_categories
  interest_strength = frequency × recency_weight
  source = 'behavior' (vs 'explicit' set by student directly)
  decay: -0.1 per month if no engagement

WRITES:
  student_content_interests   → UPSERT with new strength values

MODEL:    Algorithmic
PRIORITY: P2
```

---

### I4 · /content/recommend

```
WHAT:     Recommend creator content based on student interests
T-SERIES: T13 (student_content_interests)
          T14 (creator_projects)
TRIGGER:  Student opens discovery feed

READS:
  student_content_interests   → category interests + strength
  creator_projects (T14)      → published content metadata, tags, languages
  student_tts_preferences     → preferred language
  content_categories (T14)    → category hierarchy

COMPUTES:
  For each published content item:
    relevance_score = category_match × language_match × recency
  Sort by relevance_score DESC
  Filter: already viewed, already enrolled

WRITES:
  No DB write (real-time ranking, returned to UI)

MODEL:    sentence-transformers (embeddings for semantic match)
          pgvector (Neon · similarity search)
PRIORITY: P2
```

---

## SECTION J — CREATOR TOOLS (STUDIO PACK + CREATOR PACK)

### STUDIO PACK TOOLS (teachers / specialists)

---

### J1 · /studio/lesson-video-script

```
WHAT:     Generate script + scene breakdown for lesson video
T-SERIES: T14 (creator_projects · lesson_video type)
          T10 (lesson_plans)
TRIGGER:  Teacher uses lesson_video_generator tool

READS:
  lesson_plans (T10)          → learning objectives, activities (if exists)
  chapters                    → chapter concepts
  class_performance_snapshot  → student level for pacing

GENERATES:
  video_script:
    scene[] with: narration_text, visual_description, duration_seconds
    intro (30s) · concept_sections[] · summary (30s) · quiz_prompt
    in preferred language (22 Indian languages)

WRITES:
  creator_projects (T14)      → content_data jsonb (script)
  creator_ai_usage (T14)      → credits used

MODEL:    Groq Llama 3.1-70B (script) + Sarvam TTS (voiceover preview)
PRIORITY: P1
```

---

### J2 · /studio/voiceover

```
WHAT:     Generate professional AI voiceover for content
T-SERIES: T14 (creator_projects, creator_project_assets)
TRIGGER:  Teacher/specialist uses ai_voice_over tool

READS:
  creator_projects (T14)      → script_text, language
  specialist_offerings (T15)  → language preference (if specialist)

INPUT:    text, language (22 Indian), voice_type, speed
OUTPUT:   audio_file → stored in Cloudflare R2

WRITES:
  creator_project_assets (T14) → asset_id, r2_key, is_ai_generated=true
  creator_ai_usage (T14)      → feature_code='ai_voiceover', credits_used

MODEL:    Sarvam TTS (major languages)
          AI4Bharat IndicF5 (22 scheduled languages · 0-shot TTS)
PRIORITY: P1
```

---

### J3 · /studio/regional-dub

```
WHAT:     Dub existing video/audio content into regional language
T-SERIES: T14 (creator_projects, creator_project_assets)
TRIGGER:  Creator uses regional_language_dubbing tool

READS:
  creator_project_assets (T14) → source_video_url
  creator_projects (T14)       → source_language, target_language

PIPELINE:
  1. Extract audio from video
  2. STT → transcript (faster-whisper or Sarvam)
  3. IndicTrans2 → translate to target language
  4. IndicF5 TTS → generate dubbed audio in target language
  5. Sync audio to video (lip-sync Phase 2)

WRITES:
  creator_project_assets (T14) → new dubbed asset r2_key
  creator_ai_usage (T14)       → credits_used

MODEL:    AI4Bharat IndicTrans2 (translation)
          AI4Bharat IndicF5 (TTS)
PRIORITY: P2
```

---

### J4 · /studio/concept-animation-describe

```
WHAT:     Generate animation description / storyboard for 2D animation
T-SERIES: T14 (creator_projects · animation_2d type)
TRIGGER:  Creator uses concept_animation_2d tool

READS:
  creator_projects (T14)      → concept being animated
  chapters                    → concept description
  content_categories (T14)    → domain context

GENERATES:
  animation_storyboard:
    scene[] with: description, character_actions, timing, color_hints
    voiceover_script aligned to scenes
    export_notes for animation tool (Adobe Animate / Manim)

WRITES:
  creator_projects (T14)      → content_data jsonb (storyboard)
  creator_ai_usage (T14)      → credits_used

MODEL:    Groq Llama 3.1-70B
PRIORITY: P2
```

---

### J5 · /studio/concept-map

```
WHAT:     Generate concept map (nodes + edges) for a topic
T-SERIES: T14 (creator_projects · mind_map type)
          T10 (lesson_plans)
TRIGGER:  Teacher uses concept_map_generator tool

READS:
  concept_prerequisites       → prerequisite graph
  chapters                    → concepts in chapter
  readiness_scores            → which concepts weak (highlight in map)

GENERATES:
  concept_map_data: {
    nodes: [{id, label, type, color, importance}]
    edges: [{source, target, label, strength}]
    layout_hint: 'radial' | 'tree' | 'force'
  }

WRITES:
  creator_projects (T14)      → content_data jsonb (map data)

MODEL:    Groq Llama 3.1-70B (graph structure reasoning)
          Algorithmic (layout algorithm)
PRIORITY: P2
```

---

### J6 · /studio/interactive-lesson-hotspots

```
WHAT:     Suggest interaction points for interactive lesson builder
T-SERIES: T14 (creator_projects · interactive content)
TRIGGER:  Teacher uses interactive_lesson_builder tool

READS:
  creator_projects (T14)      → lesson content / slide data
  lesson_plans (T10)          → learning objectives
  dcaero_dimension_config (T08a) → which dimensions to target

GENERATES:
  hotspot_suggestions[]:
    position, interaction_type (quiz|reveal|video|diagram)
    content_for_hotspot
    dcaero_dimension_targeted
    estimated_engagement_boost

WRITES:
  creator_projects (T14)      → content_data jsonb (hotspot data)
  creator_ai_usage (T14)      → credits_used

MODEL:    Groq Llama 3.1-70B
PRIORITY: P3
```

---

### J7 · /studio/whiteboard-recognize

```
WHAT:     Convert whiteboard drawing/photo to clean digital diagram
T-SERIES: T14 (creator_project_assets)
TRIGGER:  Teacher uploads whiteboard photo → requests cleanup

INPUT:    image_bytes (whiteboard photo)
OUTPUT:   clean_svg or clean_png

WRITES:
  creator_project_assets (T14) → new cleaned asset

MODEL:    Gemini Flash Vision (image understanding + redrawing)
PRIORITY: P3
```

---

### J8 · /studio/slide-content-suggest

```
WHAT:     Suggest content for each slide in a slide deck
T-SERIES: T14 (creator_projects · slide_deck type)
TRIGGER:  Creator uses slide_deck_creator tool

READS:
  creator_projects (T14)      → slide titles (user defined)
  chapters                    → concept content for slides
  exam_syllabus_map (T12)     → exam relevance (prioritize content)

GENERATES per slide:
  bullet_points[] (3-5 per slide)
  suggested_visual (what image/diagram would work)
  speaker_notes (what to say while presenting)
  transition_hint

WRITES:
  creator_projects (T14)      → content_data jsonb per slide

MODEL:    Groq Llama 3.1-70B
PRIORITY: P2
```

---

### J9 · /studio/story-generate

```
WHAT:     Generate educational story (Indian scientist/artist/athlete)
T-SERIES: T14 (creator_projects · story_deck type)
TRIGGER:  Teacher/specialist uses storytelling_2d tool

READS:
  content_categories (T14)    → domain context
  creator_projects (T14)      → character hint (user input)
  student_academic_class      → grade level (vocabulary calibration)

GENERATES:
  story_content:
    character (real or fictional Indian role model)
    narrative arc (challenge → discovery → resolution)
    embedded_concept (scientific/artistic principle woven in)
    discussion_questions[] (post-story engagement)
    illustration_prompts[] (for 2D animation / drawing)

WRITES:
  creator_projects (T14)      → content_data jsonb
  creator_ai_usage (T14)      → credits_used

MODEL:    Groq Llama 3.1-70B
LANGUAGE: 22 Indian languages via IndicTrans2
PRIORITY: P2
```

---

### J10 · /studio/assessment-visual

```
WHAT:     Generate visual/diagrammatic questions for assessments
T-SERIES: T14 (creator_projects · question_bank type)
          T10 (teacher_assignments)
TRIGGER:  Teacher uses assessment_visual_builder tool

READS:
  chapters                    → concept to assess visually
  exam_syllabus_map (T12)     → exam pattern (diagram questions %)

GENERATES:
  visual_question:
    diagram_description (for rendering)
    blank_labels[] (fill in the blank on diagram)
    answer_key
    marking_scheme

WRITES:
  creator_projects (T14)      → question_bank content_data
  teacher_assignments (T10)   → if teacher-assigned

MODEL:    Groq Llama 3.1-70B (question) + DALL-E/SDXL (diagram image)
PRIORITY: P3
```

---

### CREATOR PACK TOOLS (all creators)

---

### J11 · /creator/canvas-assistant

```
WHAT:     AI design feedback for canvas creations (infographic/poster)
T-SERIES: T14 (creator_projects, creator_ai_usage)
TRIGGER:  Creator clicks "Get AI Feedback" in canvas editor

READS:
  creator_projects (T14)      → current canvas state (thumbnail/screenshot)
  content_categories (T14)    → domain (for context-aware feedback)

ANALYZES:
  visual_hierarchy (is important info prominent?)
  color_contrast (readability)
  text_density (not overcrowded)
  alignment consistency
  target_audience_match (grade level appropriate?)

WRITES:
  No direct DB write (feedback returned to UI)
  creator_ai_usage (T14)      → feature_code='ai_design_feedback'

MODEL:    Gemini Flash Vision (image analysis)
PRIORITY: P2
```

---

### J12 · /creator/thumbnail-generate

```
WHAT:     Generate thumbnail image for creator content
T-SERIES: T14 (creator_projects, creator_project_assets)
TRIGGER:  Creator requests thumbnail generation

READS:
  creator_projects (T14)      → title, description, content_type, category
  content_categories (T14)    → icon_code, color scheme

GENERATES:
  thumbnail_image (1280×720)
  style: clean, educational, subject-appropriate

WRITES:
  creator_projects (T14)      → thumbnail_url
  creator_project_assets (T14) → asset record + r2_key

MODEL:    Stable Diffusion XL (demo · local)
          Flux.1-dev (production quality)
PRIORITY: P2
```

---

### J13 · /creator/worksheet-generate

```
WHAT:     Generate complete worksheet with questions + answer key
T-SERIES: T14 (creator_projects · worksheet type)
TRIGGER:  Creator uses worksheet creator tool

READS:
  chapters                    → concept content
  exam_syllabus_map (T12)     → question format distribution
  readiness_scores            → difficulty calibration
  creator_projects (T14)      → grade_level, subject_codes

GENERATES:
  worksheet_html:
    header (title, grade, date, name line)
    sections: fill_blanks, mcq, short_answer, long_answer, diagram
    answer_key (separate page)
    marks_scheme

WRITES:
  creator_projects (T14)      → content_data jsonb (worksheet)
  triggers /docs/generate     → PDF version

MODEL:    Groq Llama 3.1-70B
PRIORITY: P1
```

---

### J14 · /creator/content-description

```
WHAT:     Generate title, description, tags for publishing
T-SERIES: T14 (creator_projects, content_tags)
TRIGGER:  Creator clicks "Publish" → auto-fill metadata

READS:
  creator_projects (T14)      → title, project_type, content snippet
  content_categories (T14)    → category context

GENERATES:
  seo_description (150 chars)
  long_description (500 chars)
  suggested_tags[] (10-15)
  suggested_difficulty
  suggested_grade_levels[]

WRITES:
  creator_projects (T14)      → description update
  content_tags (T14)          → new tags if not existing

MODEL:    Groq Llama 3.1-70B
PRIORITY: P1
```

---

### J15 · /creator/content-validate-ai

```
WHAT:     AI pre-screen creator content before human review queue
T-SERIES: T14 (content_validation_queue)
          T12 (institution_content_catalog)
TRIGGER:  Content enters content_validation_queue · Phase 2 automation

READS:
  creator_projects (T14)      → full content_data
  content_categories (T14)    → domain standards
  content_tags (T14)          → claimed subject/grade

CHECKS:
  accuracy_score: factual correctness (for academic content)
  quality_score: completeness, clarity
  pedagogy_score: age-appropriate, curriculum-aligned
  copyright_flags: plagiarism detection
  inappropriate_content: safety check

WRITES:
  content_validation_queue (T14) → ai_pre_score, ai_flags[], ai_screened_at
  content_validation_queue       → status = 'ai_screening' → 'queued' (human)

MODEL:    Groq Llama 3.1-70B (text validation)
          Gemini Flash Vision (image/video validation)
PRIORITY: P3
```

---

## SECTION K — SPECIALIST TOOLS (T15)

---

### K1 · /specialist/curriculum-generate

```
WHAT:     Generate complete course curriculum from topic/domain
T-SERIES: T15 (specialist_offerings, specialist_offering_modules)
TRIGGER:  Specialist clicks "Generate Curriculum" when creating course

READS:
  content_categories (T14)    → domain context
  specialist_profiles (T15)   → expertise_areas, session_languages
  exam_syllabus_map (T12)     → if academic domain, exam coverage
  specialist_offerings (T15)  → offering_type, target_grades, duration

GENERATES:
  course_curriculum:
    learning_outcomes[] (what students can do after)
    modules[] with:
      title, description, content_type
      duration_minutes, prerequisite_module
    assessment_plan (when to assess, how)
    certification_criteria

WRITES:
  specialist_offering_modules (T15) → all module rows

MODEL:    Groq Llama 3.1-70B
PRIORITY: P1
```

---

### K2 · /specialist/session-debrief

```
WHAT:     Generate session summary for student after live session
T-SERIES: T15 (specialist_live_sessions, specialist_session_notes)
TRIGGER:  JOB 22 post-session · Specialist marks session complete

READS:
  specialist_live_sessions (T15) → session_notes_public, session_type
  specialist_session_attendees   → duration_attended per student
  specialist_enrollments (T15)   → student context
  readiness_scores (T08b)        → pre-session readiness (comparison)

GENERATES:
  debrief_for_student:
    what_was_covered (plain language)
    key_takeaways[] (3-5 points)
    action_items[] (what student should do next)
    next_session_preview (if applicable)

WRITES:
  specialist_session_notes (T15) → notes_for_student
  nestham_followup_queue (T09)   → debrief notification to student

MODEL:    Groq Llama 3.1-70B + IndicTrans2 (student's language)
PRIORITY: P1
```

---

### K3 · /specialist/proposal-generate

```
WHAT:     Generate institutional engagement proposal document
T-SERIES: T15 (specialist_institutional_engagements)
TRIGGER:  Specialist uses institutional_proposal_builder tool

READS:
  specialist_profiles (T15)   → expertise, qualifications, rating_avg
  specialist_offerings (T15)  → relevant offerings for proposal
  institutions                → institution name, type (if known)

GENERATES:
  proposal_html:
    executive_summary
    scope_of_work (sessions, topics, outcomes)
    specialist_bio + credentials
    methodology + teaching approach
    pricing_table (with Topperzz fee noted)
    timeline + milestones
    testimonials section (from specialist_reviews T15)
    terms_and_conditions

WRITES:
  specialist_institutional_engagements (T15) → proposal_doc_url (after PDF)
  triggers /docs/generate → PDF

MODEL:    Groq Llama 3.1-70B
PRIORITY: P2
```

---

### K4 · /specialist/engagement-analyze

```
WHAT:     Analyze student engagement across specialist's offerings
T-SERIES: T15 (specialist_enrollments, specialist_session_attendees)
TRIGGER:  Specialist views analytics dashboard

READS:
  specialist_enrollments (T15) → completion_pct, status per student
  specialist_session_attendees → attendance per live session
  specialist_discussion_threads (T15) → question frequency (struggle signal)
  specialist_reviews (T15)     → rating patterns

COMPUTES:
  engagement_score per offering
  at_risk_students (low completion, absent from sessions)
  dropout_probability per student
  content_gap_signals (which modules have most questions)

WRITES:
  No direct write (analytics returned to dashboard)
  nestham_followup_queue → alert specialist for at-risk students

MODEL:    Algorithmic + Groq (narrative insights)
PRIORITY: P2
```

---

### K5 · /specialist/certificate-generate

```
WHAT:     Generate PDF completion certificate for enrolled student
T-SERIES: T15 (specialist_certificates)
TRIGGER:  JOB 24 (when enrollment.status → 'completed')

READS:
  specialist_enrollments (T15) → student completion data
  specialist_offerings (T15)   → course title, specialist_id
  specialist_profiles (T15)    → display_name, verification_badge
  users                        → student name
  creator_templates (T14)      → certificate template if custom

GENERATES:
  certificate_html with:
    student name (large, prominent)
    course/offering title
    completion date
    specialist signature (digital)
    Topperzz logo + verification seal
    QR code → topperzz.com/verify/{verification_code}

WRITES:
  specialist_certificates (T15) → certificate_url (R2), verification_code
  If talenzz_shared=true:
    Talenzz API call (Phase T18) → push to career profile

MODEL:    WeasyPrint (HTML→PDF · no LLM)
PRIORITY: P1
```

---

### K6 · /specialist/workshop-activity-design

```
WHAT:     Design activities for physical/online workshops
T-SERIES: T15 (specialist_offerings · workshop type)
TRIGGER:  Specialist building workshop content

READS:
  specialist_offerings (T15)  → domain, duration, max_students, delivery_type
  specialist_profiles (T15)   → expertise_areas
  content_categories (T14)    → domain reference

GENERATES:
  workshop_activities[]:
    activity_name, duration_minutes
    materials_needed (for physical)
    instructions (step by step)
    learning_objective
    debrief_questions[]
    energy_level (icebreaker|deepwork|reflection)

WRITES:
  specialist_offering_modules (T15) → activity content
  creator_projects (T14)            → if activity becomes publishable content

MODEL:    Groq Llama 3.1-70B
PRIORITY: P2
```

---

### K7 · /specialist/webinar-script

```
WHAT:     Generate webinar script with Q&A management structure
T-SERIES: T15 (specialist_live_sessions · webinar type)
TRIGGER:  Specialist prepares for webinar

READS:
  specialist_offerings (T15)  → title, description, duration, language
  specialist_followers (T15)  → follower interests (personalize content)
  content_categories (T14)    → domain

GENERATES:
  webinar_script:
    intro (5 min · hook + agenda)
    content_sections[] with timing
    interactive_moments (polls, Q&A windows)
    closing + CTA
    qa_management_guide (how to handle questions)
    technical_checklist (before going live)

WRITES:
  specialist_live_sessions (T15) → session preparation data

MODEL:    Groq Llama 3.1-70B
PRIORITY: P2
```

---

## SECTION L — SHARED SERVICES

---

### L1 · /search/semantic

```
WHAT:     Semantic search across all platform content
T-SERIES: T04 (concepts, chapters) · T14 (creator_projects)
          T15 (specialist_offerings)
TRIGGER:  Any search bar in any app

READS:
  Neon PostgreSQL pgvector columns:
    chapters.embedding          → if pre-embedded
    creator_projects.embedding  → if pre-embedded
    specialist_offerings.embedding
  student_content_interests (T13) → personalize results

COMPUTES:
  query_embedding = sentence-transformers(query_text)
  cosine_similarity against all embeddings
  re-rank by: relevance × user_interest_match

WRITES:
  No DB write

MODEL:    sentence-transformers all-MiniLM-L6-v2 (local · free)
          pgvector (Neon · similarity search)
PRIORITY: P2
```

---

### L2 · /embed/batch

```
WHAT:     Generate embeddings for content indexing (batch)
T-SERIES: T04 · T14 · T15
TRIGGER:  Content published → background indexing job

INPUT:    texts[] (batch of titles/descriptions)
OUTPUT:   embeddings[]

WRITES:
  chapters                    → embedding column (pgvector)
  creator_projects (T14)      → embedding column
  specialist_offerings (T15)  → embedding column

MODEL:    sentence-transformers all-MiniLM-L6-v2
PRIORITY: P2
```

---

### L3 · /docs/generate

```
WHAT:     HTML→PDF document generation (no LLM needed)
T-SERIES: T11 (parent_weekly_report)
          T12 (curriculum gap reports)
          T15 (specialist_certificates, proposals)
TRIGGER:  Any document generation request

INPUT:    template_type, data, design_config
OUTPUT:   pdf_url (Cloudflare R2)

TEMPLATES:
  certificate     → specialist_certificates (T15)
  parent_report   → parent_weekly_report (T11)
  worksheet       → creator_projects (T14)
  proposal        → specialist_institutional_engagements (T15)
  institution_report → institution analytics (T12)
  gap_analysis    → curriculum_gap_analysis (T12)

WRITES:
  Respective tables → pdf_url field
  Cloudflare R2     → stores actual PDF

MODEL:    WeasyPrint (Python HTML→PDF · no AI)
PRIORITY: P1
```

---

### L4 · /translate

```
WHAT:     Translate any text between 22 Indian languages
T-SERIES: Used by all T-series services
TRIGGER:  Any content needing translation

INPUT:    text, source_language, target_language
OUTPUT:   translated_text

USED BY:
  T11  parent_alert/generate (parent's language)
  T13  followup messages (student's language)
  T14  creator content translation
  T15  specialist session summaries

MODEL:    AI4Bharat IndicTrans2 (22 Indian + English)
PRIORITY: P1
```

---

## SUMMARY TABLE

```
SECTION  ENDPOINTS  T-SERIES       MODELS
A  CMI        3     T08a/b T09 T12  Algorithmic + Groq
B  DCAERO     2     T08a T08b       Groq Llama 3.1-70B
C  TUTOR      2     T08a T09 T13    Groq + Sarvam + AI4Bharat
D  STUDY PLAN 3     T09 T12 T13     Groq Llama 3.1-70B
E  ASSESSMENT 3     T08a T08b T10   Groq Llama 3.1-70B
F  FACULTY    6     T10 T12 T13     Groq + Algorithmic
G  PARENT     2     T11             Groq + IndicTrans2
H  INSTITUTION 2    T12             Groq + Algorithmic
I  CONTENT EXP 4    T13 T14         Sarvam + sentence-transformers
J  CREATOR    15    T14 T10 T12     Groq + Sarvam + AI4Bharat + SDXL
K  SPECIALIST  7    T15             Groq + WeasyPrint + AI4Bharat
L  SHARED      4    all             sentence-transformers + WeasyPrint + IndicTrans2

TOTAL: 53 services (+ growing as T16-T18 added)

MODELS IN USE:
  Groq Llama 3.1-70B        LLM reasoning (demo · no cost)
  Sarvam STT/TTS            Indian voice (free tier)
  AI4Bharat IndicTrans2     22-language translation (open source)
  AI4Bharat IndicF5         22-language TTS (open source)
  sentence-transformers     Embeddings (local · free)
  faster-whisper            STT fallback (local · free)
  Gemini Flash Vision       Image analysis (Google · free tier)
  Stable Diffusion XL       Image generation (local · free)
  WeasyPrint                PDF generation (Python · no API)
  Algorithmic               Math/scoring (no model needed)
```

---
*6icube-ai Full Data Lineage · T01-T15 · June 10, 2026*
*53 services · Every read/write mapped · Model per service*
