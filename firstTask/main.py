import asyncio
import json
import spade
from spade.agent import Agent
from spade.behaviour import CyclicBehaviour
from spade.message import Message


stats = {
    "m": 0,
    "M": 0,
    "s": 0,
    "p": 0,
    "e": 0,
    "average": 0.0,
    "done": False
}


class CenterBehaviour(CyclicBehaviour):
    async def run(self):
        msg = await self.receive(timeout=1)
        if msg is not None:
            data = json.loads(msg.body)
            if data["type"] == "FINAL":
                sender = str(msg.sender).split("/")[0]
                stats["average"] = data["average"]
                print(f"[CENTER] Получен итоговый ответ от {sender}: среднее = {data['average']}")
                stats["done"] = True
                self.kill()


class CenterAgent(Agent):
    async def setup(self):
        behaviour = CenterBehaviour()
        self.add_behaviour(behaviour)


class WaveBehaviour(CyclicBehaviour):
    async def on_start(self):
        if self.agent.is_leader:
            self.agent.visited = True
            self.agent.expected_replies = len(self.agent.neighbors)

            for neighbor_jid in self.agent.neighbors:
                msg = Message(to=neighbor_jid)
                msg.body = json.dumps({"type": "QUERY"})
                await self.send(msg)
                stats["m"] = stats["m"] + 1
                print(f"[{self.agent.agent_name}] -> [{neighbor_jid.split('@')[0]}]: QUERY")

            if self.agent.expected_replies == 0:
                await self.finish_node()

    async def finish_node(self):
        self.agent.finished = True
        if self.agent.is_leader:
            self.agent.sub_sum = self.agent.sub_sum / self.agent.sub_count
            stats["p"] = stats["p"] + 1

            msg = Message(to=self.agent.center_jid)
            msg.body = json.dumps({
                "type": "FINAL",
                "average": self.agent.sub_sum
            })
            await self.send(msg)
            stats["M"] = stats["M"] + 1
            print(f"[{self.agent.agent_name}] -> [CENTER]: FINAL (average={self.agent.sub_sum})")
        else:
            msg = Message(to=self.agent.parent)
            msg.body = json.dumps({
                "type": "RESULT",
                "sum": self.agent.sub_sum,
                "count": self.agent.sub_count
            })
            await self.send(msg)
            stats["m"] = stats["m"] + 1
            parent_name = self.agent.parent.split("@")[0]
            print(
                f"[{self.agent.agent_name}] -> [{parent_name}]: "
                f"RESULT (sum={self.agent.sub_sum}, count={self.agent.sub_count})"
            )
        self.kill()

    async def run(self):
        msg = await self.receive(timeout=1)
        if msg is None:
            return

        sender_jid = str(msg.sender).split("/")[0]
        sender_name = sender_jid.split("@")[0]
        data = json.loads(msg.body)
        msg_type = data["type"]

        if not self.agent.visited:
            self.agent.visited = True
            self.agent.parent = sender_jid
            self.agent.expected_replies = len(self.agent.neighbors) - 1
            print(f"[{self.agent.agent_name}] получил первый QUERY от [{sender_name}] (родитель)")

            for neighbor_jid in self.agent.neighbors:
                if neighbor_jid != self.agent.parent:
                    out_msg = Message(to=neighbor_jid)
                    out_msg.body = json.dumps({"type": "QUERY"})
                    await self.send(out_msg)
                    stats["m"] = stats["m"] + 1
                    print(f"[{self.agent.agent_name}] -> [{neighbor_jid.split('@')[0]}]: QUERY")
        else:
            if msg_type == "QUERY":
                self.agent.received_replies = self.agent.received_replies + 1
                print(f"[{self.agent.agent_name}] получил повторный QUERY по циклу от [{sender_name}]")
            elif msg_type == "RESULT":
                self.agent.sub_sum = self.agent.sub_sum + data["sum"]
                self.agent.sub_count = self.agent.sub_count + data["count"]
                stats["s"] = stats["s"] + 2
                self.agent.received_replies = self.agent.received_replies + 1
                print(
                    f"[{self.agent.agent_name}] принял RESULT от [{sender_name}]: "
                    f"текущая сумма={self.agent.sub_sum}, узлов={self.agent.sub_count}"
                )

        if self.agent.visited and not self.agent.finished:
            if self.agent.received_replies == self.agent.expected_replies:
                await self.finish_node()


class NodeAgent(Agent):
    def __init__(self, jid, password, agent_name, value, neighbors, is_leader, center_jid):
        super().__init__(jid, password)
        self.agent_name = agent_name
        self.neighbors = neighbors
        self.is_leader = is_leader
        self.center_jid = center_jid

        self.value = value
        self.sub_sum = value
        self.sub_count = 1
        stats["e"] = stats["e"] + 3

        self.visited = False
        self.finished = False
        self.parent = None
        self.expected_replies = 0
        self.received_replies = 0

    async def setup(self):
        behaviour = WaveBehaviour()
        self.add_behaviour(behaviour)


def load_config(file_path):
    with open(file_path, "r", encoding="utf-8") as f:
        return json.load(f)


def build_maps(agents_data, edges_data):
    name_to_jid = {}
    neighbors_by_name = {}
    neighbors_by_jid = {}

    for item in agents_data:
        name = item["name"]
        jid = item["jid"]
        name_to_jid[name] = jid
        neighbors_by_name[name] = []
        neighbors_by_jid[jid] = []

    for edge in edges_data:
        u_name = edge[0]
        v_name = edge[1]
        u_jid = name_to_jid[u_name]
        v_jid = name_to_jid[v_name]

        if v_name not in neighbors_by_name[u_name]:
            neighbors_by_name[u_name].append(v_name)
            neighbors_by_jid[u_jid].append(v_jid)

        if u_name not in neighbors_by_name[v_name]:
            neighbors_by_name[v_name].append(u_name)
            neighbors_by_jid[v_jid].append(u_jid)

    return neighbors_by_name, neighbors_by_jid


def get_max_distance(neighbors_by_name, start_name):
    distances = {}
    distances[start_name] = 0
    queue = [start_name]
    index = 0

    while index < len(queue):
        current = queue[index]
        index = index + 1
        for nb in neighbors_by_name[current]:
            if nb not in distances:
                distances[nb] = distances[current] + 1
                queue.append(nb)

    max_dist = 0
    for name in distances:
        if distances[name] > max_dist:
            max_dist = distances[name]

    return max_dist, len(distances)


def print_results_and_tables(agents_data, edges_data, neighbors_by_name, leader_name):
    n_nodes = len(agents_data)
    n_edges = len(edges_data)

    real_sum = 0
    for item in agents_data:
        real_sum = real_sum + item["value"]
    real_avg = real_sum / n_nodes

    depth_from_leader, visited_count = get_max_distance(neighbors_by_name, leader_name)

    print("\n" + "=" * 65)
    print("РЕЗУЛЬТАТ ВЫЧИСЛЕНИЯ")
    print("=" * 65)
    print(f"Среднее (получено мультиагентной системой): {stats['average']:.4f}")
    print(f"Среднее (проверочное значение):             {real_avg:.4f}")
    print(f"Связность графа (достижимо узлов):          {visited_count} из {n_nodes}")

    print("\n" + "=" * 65)
    print("ТАБЛИЦА 1. МЕТРИКИ АЛГОРИТМА ")
    print("=" * 65)
    print(f"| {'m':^8} | {'M':^8} | {'s':^8} | {'p':^8} | {'e':^8} |")
    print("-" * 56)
    print(
        f"| {stats['m']:^8} | {stats['M']:^8} | "
        f"{stats['s']:^8} | {stats['p']:^8} | {stats['e']:^8} |"
    )
    print("-" * 56)
    print(f"  m = {stats['m']}  (сообщения между агентами: 2*E = {2 * n_edges})")
    print(f"  M = {stats['M']}   (сообщения в центр)")
    print(f"  s = {stats['s']}  (сложения и вычитания: 2*(N-1) = {2 * (n_nodes - 1)})")
    print(f"  p = {stats['p']}   (умножения и деления: 1)")
    print(f"  e = {stats['e']}  (ячейки памяти: 3*N = {3 * n_nodes})")

    print("\n" + "=" * 59)
    print("ТАБЛИЦА 2. ПАРАМЕТРЫ ГРАФА")
    print("=" * 59)
    print(f"| {'Параметр':<32} | {'Обозн.':^8} | {'Значение':^10} |")
    print("-" * 59)
    print(f"| {'Число узлов':<32} | {'N':^8} | {n_nodes:^10} |")
    print(f"| {'Число ребер':<32} | {'E':^8} | {n_edges:^10} |")
    print(f"| {'Глубина графа':<32} | {'d':^8} | {depth_from_leader:^10} |")
    print("=" * 59)


async def main():
    config = load_config("config.json")

    agents_data = config["agents"]
    edges_data = config["edges"]
    center_data = config["center"]

    neighbors_by_name, neighbors_by_jid = build_maps(agents_data, edges_data)

    center_agent = CenterAgent(center_data["jid"], center_data["password"])
    await center_agent.start()

    non_leader_agents = []
    leader_agent = None
    leader_name = ""

    for item in agents_data:
        jid = item["jid"]
        agent = NodeAgent(
            jid=jid,
            password=item["password"],
            agent_name=item["name"],
            value=item["value"],
            neighbors=neighbors_by_jid[jid],
            is_leader=item["is_leader"],
            center_jid=center_data["jid"]
        )
        if item["is_leader"]:
            leader_agent = agent
            leader_name = item["name"]
        else:
            non_leader_agents.append(agent)

    for agent in non_leader_agents:
        await agent.start()

    await asyncio.sleep(0.3)
    await leader_agent.start()

    while not stats["done"]:
        await asyncio.sleep(0.1)

    await leader_agent.stop()
    for agent in non_leader_agents:
        await agent.stop()
    await center_agent.stop()

    print_results_and_tables(agents_data, edges_data, neighbors_by_name, leader_name)


if __name__ == "__main__":
    spade.run(main(), embedded_xmpp_server=True)
