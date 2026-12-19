"""
q_learning_grid.py -- v1
Q-learning on a small 4x4 grid world. Pure Python, no extra libraries.

Grid layout (row, column):
    S = start (0, 0)
    G = goal  (3, 3)  reward +10, episode ends
    P = pit   (1, 1)  reward -10, episode ends
    . = normal cell, each step costs -1

Actions: 0 = up, 1 = right, 2 = down, 3 = left.
The agent starts at S and learns, by trial and error, the best action
in every cell. Learning rule (Q-learning update):
    Q(s, a) += alpha * (reward + gamma * max Q(next_state) - Q(s, a))
"""

import json
import random

VERSION = "v1"
random.seed(42)  # same run, same numbers every time

# --- Grid world ---
ROWS = 4
COLS = 4
START = (0, 0)
GOAL = (3, 3)
PIT = (1, 1)
GOAL_REWARD = 10
PIT_REWARD = -10
STEP_REWARD = -1

# --- Learning settings ---
ALPHA = 0.1          # learning rate: how fast new information is believed
GAMMA = 0.9          # discount: how much future rewards matter
EPSILON_START = 1.0  # exploration: 1.0 = always a random move at first
EPSILON_MIN = 0.05   # exploration never drops below this
EPSILON_DECAY = 0.995
EPISODES = 500
MAX_STEPS = 100      # safety cap so one episode cannot run forever

ACTIONS = ["up", "right", "down", "left"]
MOVES = [(-1, 0), (0, 1), (1, 0), (0, -1)]  # up, right, down, left
ARROWS = ["^", ">", "v", "<"]


def to_state(row, col):
    """(row, col) -> single state number, 0 to 15."""
    return row * COLS + col


def to_pos(state):
    """state number -> (row, col)."""
    return divmod(state, COLS)


def step(state, action):
    """One move. Returns (next_state, reward, done)."""
    row, col = to_pos(state)
    d_row, d_col = MOVES[action]
    new_row = min(max(row + d_row, 0), ROWS - 1)
    new_col = min(max(col + d_col, 0), COLS - 1)
    if (new_row, new_col) == GOAL:
        return to_state(new_row, new_col), GOAL_REWARD, True
    if (new_row, new_col) == PIT:
        return to_state(new_row, new_col), PIT_REWARD, True
    return to_state(new_row, new_col), STEP_REWARD, False


def print_grid():
    print("Grid (4x4):")
    for row in range(ROWS):
        cells = []
        for col in range(COLS):
            if (row, col) == START:
                cells.append("S")
            elif (row, col) == GOAL:
                cells.append("G")
            elif (row, col) == PIT:
                cells.append("P")
            else:
                cells.append(".")
        print(" ".join(cells))
    print("S = start, G = goal (+10), P = pit (-10), every step = -1")


def choose_action(state, q_table, epsilon):
    """Epsilon-greedy: usually the best known action, sometimes random."""
    if random.random() < epsilon:
        return random.randrange(len(ACTIONS))
    best_value = max(q_table[state])
    return q_table[state].index(best_value)


def main():
    print("Q-learning Grid World -- " + VERSION)
    print_grid()

    # Q-table: 16 states x 4 actions, all zeros at the start.
    q_table = [[0.0] * len(ACTIONS) for _ in range(ROWS * COLS)]

    epsilon = EPSILON_START
    episode_rewards = []

    for episode in range(1, EPISODES + 1):
        state = to_state(*START)
        total_reward = 0
        for _ in range(MAX_STEPS):
            action = choose_action(state, q_table, epsilon)
            next_state, reward, done = step(state, action)
            total_reward += reward
            # Q-learning update. No future value after a terminal state.
            future = 0.0 if done else max(q_table[next_state])
            q_table[state][action] += ALPHA * (
                reward + GAMMA * future - q_table[state][action]
            )
            state = next_state
            if done:
                break
        episode_rewards.append(total_reward)
        epsilon = max(EPSILON_MIN, epsilon * EPSILON_DECAY)
        if episode % 50 == 0:
            recent = episode_rewards[-50:]
            print(
                "Episodes %d-%d: average reward %.1f"
                % (episode - 49, episode, sum(recent) / len(recent))
            )

    print("Training done. Epsilon ended at %.2f" % epsilon)

    # --- Greedy test run: no random moves, follow the learned table ---
    print("\nGreedy test run (no random moves):")
    state = to_state(*START)
    path = [to_pos(state)]
    total_reward = 0
    for _ in range(MAX_STEPS):
        action = q_table[state].index(max(q_table[state]))
        next_state, reward, done = step(state, action)
        total_reward += reward
        print(
            "%s --%s--> %s  reward %d"
            % (to_pos(state), ACTIONS[action], to_pos(next_state), reward)
        )
        state = next_state
        path.append(to_pos(state))
        if done:
            break
    print("Test run: %d steps, total reward %d" % (len(path) - 1, total_reward))

    # --- Learned policy as arrows ---
    print("\nLearned policy (best action in each cell):")
    for row in range(ROWS):
        cells = []
        for col in range(COLS):
            if (row, col) == GOAL:
                cells.append("G")
            elif (row, col) == PIT:
                cells.append("P")
            else:
                state = to_state(row, col)
                best = q_table[state].index(max(q_table[state]))
                cells.append(ARROWS[best])
        print(" ".join(cells))

    # --- Q-table ---
    print("\nQ-table (rows = states 0-15, columns = up, right, down, left):")
    for state in range(ROWS * COLS):
        values = " ".join("%6.2f" % value for value in q_table[state])
        print("state %2d %s : %s" % (state, to_pos(state), values))

    # --- Save results ---
    results = {
        "version": VERSION,
        "settings": {
            "alpha": ALPHA,
            "gamma": GAMMA,
            "epsilon_start": EPSILON_START,
            "epsilon_min": EPSILON_MIN,
            "epsilon_decay": EPSILON_DECAY,
            "episodes": EPISODES,
        },
        "episode_rewards": episode_rewards,
        "greedy_path": [list(pos) for pos in path],
        "greedy_total_reward": total_reward,
        "q_table": [[round(value, 4) for value in row] for row in q_table],
    }
    with open("q_learning_results.json", "w", encoding="utf-8") as f:
        json.dump(results, f, indent=2)
    print("\nResults saved to q_learning_results.json")


if __name__ == "__main__":
    main()
