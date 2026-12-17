import json
import random
import spade
from pathlib import Path

from agents import NodeAgent, LVPBehaviour

def load_config():
    with open(Path(__file__).with_name("config.json"), encoding="utf-8") as file:
        return json.load(file)


def update_edges(config, active_edges):
    for edge in config["blinking_edges"]:
        if random.random() < config["switch_probability"]:
            a, b = edge
            if edge in active_edges:
                active_edges.remove(edge)
                print(f"Отключено ребро: {a} -- {b}")
            else:
                active_edges.append(edge)
                print(f"Включено ребро: {a} -- {b}")


async def run_iteration(agents, active_edges):
    for agent in agents.values():
        agent.neighbors = []

    for a, b in active_edges:
        agents[a].neighbors.append(str(agents[b].jid))
        agents[b].neighbors.append(str(agents[a].jid))

    behaviours = []
    for agent in agents.values():
        behaviour = LVPBehaviour()
        agent.add_behaviour(behaviour)
        behaviours.append(behaviour)

    for behaviour in behaviours:
        await behaviour.join()
        if isinstance(behaviour.exit_code, Exception):
            raise behaviour.exit_code


def print_values(agents):
    for name, agent in agents.items():
        print(f"{name}={agent.value:.4f}", end="  ")
    print()


async def main():
    config = load_config()
    print(f"Параметры LVP: alpha = {config['alpha']}, epsilon = {config['epsilon']}")
    agents = {}
    active_edges = config["edges"] + config["blinking_edges"]
    real_avg = sum(item["value"] for item in config["agents"]) / len(config["agents"])

    try:
        for item in config["agents"]:
            agent = NodeAgent(item, config["alpha"], config["noise"], config["max_delay"])
            await agent.start()
            agents[item["name"]] = agent

        print("Итерация 0:")
        print_values(agents)
        iteration = 0
        max_error = max(abs(agent.value - real_avg) for agent in agents.values())

        while max_error >= config["epsilon"] and iteration < config["max_iterations"]:
            iteration += 1
            print(f"\nИтерация {iteration}:")
            update_edges(config, active_edges)
            await run_iteration(agents, active_edges)
            print_values(agents)
            max_error = max(abs(agent.value - real_avg) for agent in agents.values())
            print(f"Максимальная ошибка: {max_error:.4f}")

        print("\nРезультат")
        if max_error < config["epsilon"]:
            print("Все агенты достигли заданной точности.")
        else:
            print("Достигнут лимит итераций. Заданная точность не достигнута.")

        result_agent = agents["agent1"]
        result_agent.print_result()
        print(f"Точное среднее арифметическое:  {real_avg:.4f}")
        print(f"Количество итераций: {iteration}")
    finally:
        for agent in agents.values():
            await agent.stop()


if __name__ == "__main__":
    spade.run(main(), embedded_xmpp_server=True)