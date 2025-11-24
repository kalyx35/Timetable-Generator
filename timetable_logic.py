import random
import copy
from collections import defaultdict

# Configuration / Constants
DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri"]
SLOTS_PER_DAY = 5
TOTAL_SLOTS = len(DAYS) * SLOTS_PER_DAY  # 25
# HSA parameters (tweakable)
HM_SIZE = 8            # Harmony Memory size
MAX_IMPROVISATIONS = 1200  # number of iterations
HMCR = 0.9             # Harmony Memory Consideration Rate
PAR = 0.3              # Pitch Adjustment Rate
BW = 1                 # Bandwidth (used for local adjustment) - small integer shift
RANDOM_SEED = None     # set to int for reproducible results

# Utilities
def idx_to_day_slot(idx):
    day = DAYS[idx // SLOTS_PER_DAY]
    slot = idx % SLOTS_PER_DAY
    return day, slot

def day_slot_to_idx(day, slot):
    return DAYS.index(day) * SLOTS_PER_DAY + slot

def create_empty_days_structure():
    return {d: [None] * SLOTS_PER_DAY for d in DAYS}

# Fitness function
def fitness_solution(solution, subjects_list, subj_week_counts, subj_teacher_map, classes):
    """
    Lower is better.
    Penalties:
      - missing sessions for a subject in a class (high)
      - teacher clashes (high)
      - too many sessions for a subject (small)
      - gaps/imbalance (small, optional)
    """
    PEN_MISSING = 100
    PEN_TEACHER_CLASH = 120
    PEN_OVERSHOOT = 5
    PEN_GAP = 0.5

    total_penalty = 0.0

    # 1) Missing / Overshoot sessions per class
    for c in classes:
        slots = solution[c]
        counts = defaultdict(int)
        for s in slots:
            if s is not None:
                counts[s] += 1
        for subj in subjects_list:
            required = subj_week_counts.get(subj, 0)
            have = counts.get(subj, 0)
            if have < required:
                total_penalty += PEN_MISSING * (required - have)
            elif have > required:
                total_penalty += PEN_OVERSHOOT * (have - required)

        # optional: penalize too many free-run clustering/gaps (encourage spread)
        # compute number of contiguous empty slots as mild penalty
        empties = 0
        for i in range(TOTAL_SLOTS):
            if slots[i] is None:
                empties += 1
        # small penalty for empties is not desired; skip

    # 2) Teacher clashes across classes
    # For each teacher, for each timeslot index, ensure at most one class uses them
    # Build teacher usage per timeslot
    teacher_usage = {t: [0] * TOTAL_SLOTS for t in set(subj_teacher_map.values())}
    for c in classes:
        slots = solution[c]
        for idx, sub in enumerate(slots):
            if sub is None:
                continue
            teacher = subj_teacher_map.get(sub)
            if teacher is None:
                continue
            teacher_usage[teacher][idx] += 1

    for teacher, usage in teacher_usage.items():
        for u in usage:
            if u > 1:
                # each extra clash is heavily penalized
                total_penalty += PEN_TEACHER_CLASH * (u - 1)

    # 3) Soft preference: distribute subject sessions across days (mild)
    # Encourage not putting all same subject in same day: small penalty
    for c in classes:
        slots = solution[c]
        subj_day_counts = defaultdict(lambda: defaultdict(int))  # subj -> day -> count
        for idx, sub in enumerate(slots):
            if sub is None:
                continue
            day, _ = idx_to_day_slot(idx)
            subj_day_counts[sub][day] += 1
        for sub, dcounts in subj_day_counts.items():
            # penalty for max per day > 2 (mild)
            if max(dcounts.values()) > 2:
                total_penalty += PEN_GAP * (max(dcounts.values()) - 2)

    return total_penalty

# Initial solution builders
def random_greedy_solution(subjects_list, subj_teacher_map, subj_week_counts, classes):
    """
    Build one solution using randomized greedy placement:
    For each class, attempt to place required sessions by trying random indices,
    while avoiding immediate teacher clashes within a local teacher map.
    """
    solution = {}
    # create empty teacher timetable for clash checks
    teacher_tables = {t: [None] * TOTAL_SLOTS for t in set(subj_teacher_map.values())}

    # order subjects by descending required sessions (helps place big hitters first)
    ordered_subjects = sorted(subjects_list, key=lambda s: -subj_week_counts.get(s, 0))

    for c in classes:
        slots = [None] * TOTAL_SLOTS
        # try to place each subject required times
        for subj in ordered_subjects:
            required = subj_week_counts.get(subj, 0)
            attempts = 0
            placed = 0
            tries = list(range(TOTAL_SLOTS))
            random.shuffle(tries)
            for idx in tries:
                if placed >= required:
                    break
                # check teacher conflict
                teacher = subj_teacher_map[subj]
                if teacher_tables[teacher][idx] is None and slots[idx] is None:
                    slots[idx] = subj
                    teacher_tables[teacher][idx] = f"{subj} ({c})"
                    placed += 1
                attempts += 1
                if attempts > TOTAL_SLOTS * 2:
                    break
            # if not enough placed, leave missing (fitness will penalize)
        solution[c] = slots
    return solution

def clone_solution(sol):
    return {c: list(slots) for c, slots in sol.items()}

# HSA Core
def harmony_search(subjects_list, subj_teacher_map, subj_week_counts, classes):
    """
    Returns a single best solution found by HSA (dictionary class->slots[]).
    """

    if RANDOM_SEED is not None:
        random.seed(RANDOM_SEED)

    # 1) Initialize Harmony Memory (HM) with HM_SIZE solutions
    HM = []
    HM_fitness = []

    for _ in range(HM_SIZE):
        sol = random_greedy_solution(subjects_list, subj_teacher_map, subj_week_counts, classes)
        fit = fitness_solution(sol, subjects_list, subj_week_counts, subj_teacher_map, classes)
        HM.append(sol)
        HM_fitness.append(fit)

    # track best
    best_idx = min(range(len(HM_fitness)), key=lambda i: HM_fitness[i])
    best_sol = clone_solution(HM[best_idx])
    best_fit = HM_fitness[best_idx]

    # 2) Main improvisation loop
    for it in range(MAX_IMPROVISATIONS):
        # create new solution by improvisation
        new_sol = {c: [None] * TOTAL_SLOTS for c in classes}

        # For each class and each timeslot, decide value based on HMCR and PAR
        for c in classes:
            for idx in range(TOTAL_SLOTS):
                if random.random() < HMCR:
                    # pick value from HM (memory consideration)
                    donor_sol = random.choice(HM)
                    val = donor_sol[c][idx]
                    # pitch adjustment
                    if val is not None and random.random() < PAR:
                        # attempt small local move: shift subject to nearby timeslot within same class
                        shift = random.choice([-BW, BW, 0])
                        new_idx = idx + shift
                        if 0 <= new_idx < TOTAL_SLOTS:
                            # if destination empty in this new_sol, we move it
                            if new_sol[c][new_idx] is None:
                                new_sol[c][new_idx] = val
                            else:
                                # fallback: place at idx if free
                                if new_sol[c][idx] is None:
                                    new_sol[c][idx] = val
                        else:
                            if new_sol[c][idx] is None:
                                new_sol[c][idx] = val
                    else:
                        if new_sol[c][idx] is None:
                            new_sol[c][idx] = val
                else:
                    # random selection (from allowed subjects or None)
                    # allow None to enable free slots
                    candidates = [None] + subjects_list[:]
                    val = random.choice(candidates)
                    if new_sol[c][idx] is None:
                        new_sol[c][idx] = val

        # Repair step: attempt to satisfy teacher clash constraints and required counts
        #  - First, fill duplicates that create teacher clashes by removing extras (set to None)
        #  - Then try to add missing sessions for subjects with deficits

        # Build teacher usage map
        teacher_usage = defaultdict(list)  # teacher -> list of (class, idx)
        for c in classes:
            for idx, sub in enumerate(new_sol[c]):
                if sub is None:
                    continue
                t = subj_teacher_map[sub]
                teacher_usage[t].append((c, idx))

        # Remove clashes: if teacher has more than 1 class in same slot, keep one and set others None
        for t, usages in teacher_usage.items():
            # group by timeslot idx
            by_idx = defaultdict(list)
            for c, idx in usages:
                by_idx[idx].append(c)
            for idx, clslist in by_idx.items():
                if len(clslist) > 1:
                    # keep one randomly, remove others
                    keep = random.choice(clslist)
                    for c in clslist:
                        if c != keep:
                            new_sol[c][idx] = None

        # Count per class per subject and attempt to fill deficits greedily (respecting teacher availability)
        for c in classes:
            counts = defaultdict(int)
            for sub in new_sol[c]:
                if sub is not None:
                    counts[sub] += 1

            # For each subject try to reach required count
            for subj in subjects_list:
                required = subj_week_counts.get(subj, 0)
                if counts[subj] >= required:
                    continue
                need = required - counts[subj]
                # try to place 'need' occurrences at empty slots where teacher free
                empty_indices = [i for i, v in enumerate(new_sol[c]) if v is None]
                random.shuffle(empty_indices)
                for idx in empty_indices:
                    if need <= 0:
                        break
                    teacher = subj_teacher_map[subj]
                    # check teacher free at idx across other classes in new_sol
                    teacher_busy = False
                    for other_c in classes:
                        if other_c == c:
                            continue
                        other_val = new_sol[other_c][idx]
                        if other_val is not None and subj_teacher_map[other_val] == teacher:
                            teacher_busy = True
                            break
                    if not teacher_busy:
                        new_sol[c][idx] = subj
                        need -= 1

        # Evaluate new solution
        new_fit = fitness_solution(new_sol, subjects_list, subj_week_counts, subj_teacher_map, classes)

        # If new is better than worst in HM, replace worst
        worst_idx = max(range(len(HM_fitness)), key=lambda i: HM_fitness[i])
        if new_fit < HM_fitness[worst_idx]:
            HM[worst_idx] = new_sol
            HM_fitness[worst_idx] = new_fit

            # update best
            if new_fit < best_fit:
                best_fit = new_fit
                best_sol = clone_solution(new_sol)

        # Optional termination: if perfect fitness 0 reached
        if best_fit == 0:
            break

    return best_sol

# Public API: generate_class_timetables
def generate_class_timetables(subjects, classes):
    """
    Wrapper function to adapt existing build_timetables() to Flask.
    subjects = list of dicts: [{"name":..., "teacher":..., "sessions":...}]
    classes = list of class names
    Returns: dict mapping class_name -> { "slots": [...], "days": {day: [..]} }
    """
    subjects_list = [s["name"] for s in subjects]
    subj_teacher_map = {s["name"]: s["teacher"] for s in subjects}
    subj_week_counts = {s["name"]: s["sessions"] for s in subjects}

    # Run HSA to get an allocation for every class as lists of length TOTAL_SLOTS
    best_sol = harmony_search(subjects_list, subj_teacher_map, subj_week_counts, classes)

    # Convert to JSON-friendly structure
    result = {}
    for cname in classes:
        linear_slots = best_sol[cname]
        # create days dict
        days = {}
        for i in range(TOTAL_SLOTS):
            day, slot = idx_to_day_slot(i)
            if day not in days:
                days[day] = [None] * SLOTS_PER_DAY
            days[day][slot] = linear_slots[i]
        result[cname] = {
            "slots": [f"{i+9}-{i+10}" for i in range(SLOTS_PER_DAY)],
            "days": days
        }

    return result

# Public API: generate_teacher_timetables
def generate_teacher_timetables(class_tables, subj_teacher_map):
    """
    Rebuild teacher-wise view from the class timetable output.
    class_tables: { class: { "slots": [...], "days": {day: [..]} } }
    subj_teacher_map: { subject: teacher }
    """
    teacher_view = {}

    # Create an empty timetable for every teacher
    all_teachers = set(subj_teacher_map.values())
    sample_slots = next(iter(class_tables.values()))["slots"] if class_tables else [f"{i+9}-{i+10}" for i in range(SLOTS_PER_DAY)]
    for t in all_teachers:
        teacher_view[t] = {
            "slots": sample_slots,
            "days": {d: [None] * SLOTS_PER_DAY for d in DAYS}
        }

    # Fill teacher timetables from class timetables
    for cname, table in class_tables.items():
        for day, slots in table["days"].items():
            for i, entry in enumerate(slots):
                if entry is None:
                    continue
                # entry is subject name
                subject = entry
                teacher = subj_teacher_map.get(subject)
                if teacher is None:
                    continue
                teacher_view[teacher]["days"][day][i] = f"{subject} ({cname})"

    return teacher_view

# If executed directly, keep previous interactive behavior
if __name__ == "__main__":
    # fallback CLI should behave like before when run standalone
    def get_user_input():
        subjects_list = []
        subj_teacher_map = {}
        subj_week_counts = {}
        n = int(input("Enter number of subjects: "))
        for i in range(n):
            print(f"\nSubject {i+1}:")
            sname = input("  Subject name: ").strip()
            tname = input("  Teacher name: ").strip()
            wcount = int(input("  Number of classes per week (per class): "))
            subjects_list.append(sname)
            subj_teacher_map[sname] = tname
            subj_week_counts[sname] = wcount

        classes = []
        c = int(input("\nEnter number of classrooms (classes): "))
        for i in range(c):
            cname = input(f"  Name of Class {i+1}: ").strip()
            classes.append(cname)

        print("\nUsing 5 days (Mon-Fri) and 5 slots/day → 25 slots per class.\n")
        return subjects_list, subj_teacher_map, subj_week_counts, classes

    subjects_list, subj_teacher_map, subj_week_counts, classes = get_user_input()
    class_tt = generate_class_timetables(
        [{"name": s, "teacher": subj_teacher_map[s], "sessions": subj_week_counts[s]} for s in subjects_list],
        classes
    )

    # print class timetables
    for cname, table in class_tt.items():
        print(f"\n===== TIMETABLE FOR {cname} =====")
        for day in DAYS:
            print(f"\n--- {day} ---")
            for i in range(SLOTS_PER_DAY):
                sub = table["days"][day][i]
                if sub is None:
                    print(f"{i+9}-{i+10}: FREE")
                else:
                    print(f"{i+9}-{i+10}: {sub} ({subj_teacher_map[sub]})")

