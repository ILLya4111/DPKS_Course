"""Графічний інтерфейс застосунку Tkinter."""
from __future__ import annotations
import csv
import threading
import queue
import tkinter as tk
from tkinter import filedialog, ttk
import networkx as nx
from topology import make_graph, map_to_mesh, Node
from metrics import cost_metrics
from routing import BroadcastResult, one_to_one, one_to_all, all_to_all
from simulation import parallel_all_to_all, matrix_multiplication_experiment

def format_experiment_table(rows: list[dict]) -> str:
    """Вирівняна текстова таблиця для моноширинного поля результатів."""
    widths = (18, 5, 5, 8, 9, 10)
    def line(name, n, edges, rounds, transmissions, verified):
        return (f"{str(name):<{widths[0]}} | {str(n):>{widths[1]}} | "
                f"{str(edges):>{widths[2]}} | {str(rounds):>{widths[3]}} | "
                f"{str(transmissions):>{widths[4]}} | {str(verified):^{widths[5]}}")

    result = ["ПОРІВНЯННЯ МНОЖЕННЯ МАТРИЦЬ (seed=17)",
              line("Топологія", "N", "E", "Тактів", "Передач", "Перевірено")]
    result.append("-" * len(result[-1]))
    for row in rows:
        result.append(line(row["Топологія"], row["N"], row["E"],
                           row["Тактів"], row["Передач"],
                           "Так" if row["Правильний_результат"] else "Ні"))
    result.append("Умови: однакові матриці та однакова тактова модель.")
    return "\n".join(result)


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Курсова — модифікована решітчаста топологія")
        self.geometry("1210x760")
        self.minsize(1000, 650)
        self.configure(bg="#f1f5f9")
        self.m_var = tk.StringVar(value="4")
        self.source_var = tk.StringVar(value="0,0")
        self.target_var = tk.StringVar(value="3,3")
        self.mode_var = tk.StringVar(value="Модифікована решітка")
        self.status = tk.StringVar(value="Готово")
        self.failed_nodes: set[Node] = set()
        self.failed_edges: set[frozenset[Node]] = set()
        self.route: list[Node] = []
        self.broadcast: BroadcastResult | None = None
        self.metrics_rows: list[tuple[str, dict]] = []
        self.experiment_rows: list[dict] = []
        self.graph = make_graph(4)
        self.click_mode = tk.BooleanVar(value=False)
        self._selected_source: Node | None = None
        self.selection_hint = tk.StringVar(value="Клік по вузлах: виберіть джерело → приймач")
        self._generation = 0
        self._metrics_generation = None
        self._metrics_logged_generation = None
        self._experiment_generation = None
        self._last_valid_mode = self.mode_var.get()
        self._last_valid_size = self.m_var.get()
        self._results = queue.SimpleQueue()
        self._task_ids: dict[str, int] = {}
        self.draw_positions: dict[Node, tuple[float, float]] = {}
        self.build_ui()
        self.after(40, self._drain_queue)
        self.redraw()
        self.log("Програма готова. Без галочки «Відмови мишею» вибери два вузли для ONE-TO-ONE; з галочкою натискання змінює стан вузла.")

    def build_ui(self):
        top = ttk.Frame(self, padding=10)
        top.pack(fill="x")
        ttk.Label(top, text="Топологія:").pack(side="left", padx=(0, 5))
        self.mode_combo = ttk.Combobox(top, textvariable=self.mode_var, state="readonly", width=22,
                     values=["Модифікована решітка", "Звичайна решітка", "Тор"])
        self.mode_combo.pack(side="left", padx=4)
        ttk.Label(top, text="Розмір m×m:").pack(side="left", padx=(12, 4))
        self.size_combo = ttk.Combobox(top, textvariable=self.m_var, state="readonly", width=6, values=["4", "6", "8", "10", "16", "20", "30"])
        self.size_combo.pack(side="left", padx=4)
        ttk.Checkbutton(top, text="Відмови мишею", variable=self.click_mode, command=self.on_click_mode_changed).pack(side="left", padx=12)
        ttk.Button(top, text="Очистити відмови", command=self.clear_failures).pack(side="left", padx=5)

        controls = ttk.Frame(self, padding=(12, 0, 12, 6))
        controls.pack(fill="x")
        ttk.Label(controls, text="Джерело (рядок,стовпець):").pack(side="left")
        ttk.Entry(controls, textvariable=self.source_var, width=9).pack(side="left", padx=5)
        ttk.Label(controls, text="Приймач:").pack(side="left", padx=(8, 0))
        ttk.Entry(controls, textvariable=self.target_var, width=9).pack(side="left", padx=5)
        ttk.Button(controls, text="ONE-TO-ONE", command=self.do_route).pack(side="left", padx=5)
        ttk.Button(controls, text="ONE-TO-ALL", command=self.do_broadcast).pack(side="left", padx=5)
        ttk.Button(controls, text="ALL-TO-ALL", command=self.do_all).pack(side="left", padx=5)
        ttk.Button(controls, text="Характеристики", command=self.do_metrics).pack(side="left", padx=5)
        ttk.Button(controls, text="Експорт CSV", command=self.export_csv).pack(side="left", padx=5)

        advanced = ttk.Frame(self, padding=(12, 0, 12, 6))
        advanced.pack(fill="x")
        ttk.Label(advanced, text="Додаткові дослідження:").pack(side="left", padx=(0,8))
        ttk.Button(advanced, text="Відображення на решітку", command=self.do_mapping).pack(side="left",padx=5)
        ttk.Button(advanced, text="Тактовий ALL-TO-ALL", command=self.do_parallel_all).pack(side="left",padx=5)
        ttk.Button(advanced, text="Множення матриць", command=self.do_matrix).pack(side="left",padx=5)
        ttk.Button(advanced, text="Порівняти симуляції", command=self.do_experiments).pack(side="left",padx=5)
        ttk.Button(advanced, text="Експорт симуляцій CSV", command=self.export_experiments).pack(side="left",padx=5)

        main = ttk.Panedwindow(self, orient="horizontal")
        main.pack(fill="both", expand=True, padx=10, pady=6)
        drawing = ttk.Frame(main)
        right = ttk.Frame(main, width=390)
        main.add(drawing, weight=3)
        main.add(right, weight=2)
        ttk.Label(drawing, textvariable=self.selection_hint, foreground="#475569").pack(anchor="w", pady=(0, 4))
        self.canvas = tk.Canvas(drawing, background="white", highlightthickness=1,
                                highlightbackground="#cbd5e1")
        self.canvas.pack(fill="both", expand=True)
        self.canvas.bind("<Configure>", lambda _: self.redraw())
        self.canvas.bind("<Button-1>", self.canvas_click)
        self.mode_combo.bind("<<ComboboxSelected>>", lambda event: self.build_graph())
        self.size_combo.bind("<<ComboboxSelected>>", lambda event: self.build_graph())

        output_header = ttk.Frame(right)
        output_header.pack(fill="x", pady=(2, 5))
        ttk.Label(output_header, text="Результати та пояснення", font=("Segoe UI", 11, "bold")).pack(side="left")
        ttk.Button(output_header, text="Очистити", command=self.clear_output).pack(side="right")
        self.output = tk.Text(right, wrap="none", font=("Consolas", 10), bg="#fbfdff", height=25)
        self.output.pack(fill="both", expand=True)
        self.hscroll = ttk.Scrollbar(right, orient="horizontal", command=self.output.xview)
        self.hscroll.pack(fill="x")
        self.output.configure(xscrollcommand=lambda first, last: self._sync_horizontal(first,last))
        self.output.configure(state="disabled")
        ttk.Label(right, text="Позначення: сині — вузли; зелені — маршрут; червоні — відмова; бірюзові — діагоналі", wraplength=380).pack(anchor="w", pady=5)
        ttk.Label(self, textvariable=self.status, padding=7).pack(fill="x")

    def _sync_horizontal(self, first, last):
        self.hscroll.set(first, last)

    def _invalidate(self, topology_changed: bool = False):
        self._generation += 1
        self.route=[]
        self.broadcast=None
        self._selected_source=None
        self._set_selection_hint()
        if topology_changed:
            self.metrics_rows=[]
            self.experiment_rows=[]
            self._metrics_generation=None
            self._metrics_logged_generation=None
            self._experiment_generation=None

    def _error(self, message: str):
        self._selected_source=None
        self._set_selection_hint()
        self.route=[]
        self.broadcast=None
        self.redraw()
        self.log("ПОМИЛКА: " + str(message))
        self.status.set("Помилка: " + str(message))

    def log(self, msg: str):
        self.output.configure(state="normal")
        self.output.insert("end", msg+"\n\n")
        self.output.see("end")
        self.output.configure(state="disabled")

    def clear_output(self):
        """Очищує журнал, не змінюючи граф і результати обчислень."""
        self.output.configure(state="normal")
        self.output.delete("1.0", "end")
        self.output.configure(state="disabled")
        self._metrics_logged_generation = None
        self.status.set("Результати очищено")

    def get_m(self) -> int:
        m = int(self.m_var.get())
        if m < 2 or m > 30 or (self.mode_var.get() == "Модифікована решітка" and m%2):
            raise ValueError("m має бути від 2 до 30; для модифікованої топології — парне")
        return m

    def build_graph(self):
        try:
            m = self.get_m()
            kind = {"Модифікована решітка":"modified", "Звичайна решітка":"mesh", "Тор":"torus"}[self.mode_var.get()]
            new_graph = make_graph(m, kind)
        except Exception as exc:
            self.mode_var.set(self._last_valid_mode)
            self.m_var.set(self._last_valid_size)
            self._error(f"Неправильні параметри: {exc}. Залишено попередню топологію.")
            return
        self.graph = new_graph
        self._last_valid_mode = self.mode_var.get()
        self._last_valid_size = self.m_var.get()
        self.failed_nodes.clear()
        self.failed_edges.clear()
        self._invalidate(topology_changed=True)
        self.source_var.set("0,0")
        self.target_var.set(f"{m-1},{m-1}")
        self.redraw()
        self.log(f"Побудовано {kind}: {len(self.graph)} вузлів, {self.graph.number_of_edges()} зв'язків. Попередні розрахунки скинуто.")
        self.status.set(f"Побудовано {m}×{m}")

    def parse_node(self, raw: str) -> Node:
        try:
            a, b = [int(x.strip()) for x in raw.replace(";", ",").split(",")]
        except Exception as exc:
            raise ValueError("Введи координати як 0,0 або 3,3") from exc
        if (a,b) not in self.graph:
            raise ValueError(f"Вузла {(a,b)} немає в цій топології")
        return a,b

    def clear_failures(self):
        self.failed_nodes.clear()
        self.failed_edges.clear()
        self._invalidate()
        self.redraw()
        self.log("Відмови очищено")
        self.status.set("Відмови очищено")

    def _set_selection_hint(self):
        if self.click_mode.get():
            msg = "Режим відмов: натисніть на вузол, щоб змінити його стан"
        elif self._selected_source is not None:
            msg = f"Джерело {self._selected_source} вибрано → натисніть на приймач"
        else:
            msg = "Маршрутизація мишею: 1-й клік — джерело, 2-й — приймач"
        self.selection_hint.set(msg)

    def _reset_mouse_selection(self):
        """Завершує незакінчений вибір пари, якщо запущено іншу дію."""
        if self._selected_source is not None:
            self._selected_source = None
            self._set_selection_hint()
            self.redraw()

    def on_click_mode_changed(self):
        self._selected_source = None
        self._set_selection_hint()
        self.redraw()

    def canvas_click(self, event):
        if not self.draw_positions:
            return
        close = min(self.draw_positions, key=lambda node:
                    (self.draw_positions[node][0]-event.x)**2+(self.draw_positions[node][1]-event.y)**2)
        x,y = self.draw_positions[close]
        if (x-event.x)**2+(y-event.y)**2 > 18**2:
            return
        if self.click_mode.get():
            self._selected_source = None
            if close in self.failed_nodes:
                self.failed_nodes.remove(close)
            else:
                self.failed_nodes.add(close)
            self._invalidate()
            self.redraw()
            self.log(f"Поточні несправні вузли: {sorted(self.failed_nodes)}")
            self.status.set(f"Несправних вузлів: {len(self.failed_nodes)}")
            return
        if self._selected_source is None:
            self.route = []
            self.broadcast = None
            self._selected_source = close
            self.source_var.set(f"{close[0]},{close[1]}")
            self._set_selection_hint()
            self.status.set(f"Джерело {close} вибрано. Виберіть приймач")
            self.redraw()
        else:
            self.target_var.set(f"{close[0]},{close[1]}")
            self._selected_source = None
            self.do_route()

    def draw_connection(self, a, b, color, width):
        """Єдиний спосіб малювання ребер, включно з циклічними ребрами тора."""
        c=self.canvas
        x1,y1=self.draw_positions[a];x2,y2=self.draw_positions[b]
        if self.graph.graph.get('kind') == 'torus' and (abs(a[0]-b[0])>1 or abs(a[1]-b[1])>1):
            m=self.graph.graph['m']
            xs=[p[0] for p in self.draw_positions.values()]
            ys=[p[1] for p in self.draw_positions.values()]
            if a[0]==b[0]:
                cy=min(ys)-24 if a[0]<m/2 else max(ys)+24
                c.create_line(x1,y1,(x1+x2)/2,cy,x2,y2,
                              smooth=True,splinesteps=30,fill=color,width=width)
            else:
                cx=min(xs)-24 if a[1]<m/2 else max(xs)+24
                c.create_line(x1,y1,cx,(y1+y2)/2,x2,y2,
                              smooth=True,splinesteps=30,fill=color,width=width)
        else:
            c.create_line(x1,y1,x2,y2,fill=color,width=width)

    def redraw(self):
        if not hasattr(self, "canvas"):
            return
        c = self.canvas
        c.delete("all")
        if not self.graph or self.graph.graph.get("kind") == "hypercube":
            return
        m = self.graph.graph['m']
        w=max(c.winfo_width(),420); h=max(c.winfo_height(),420)
        size=min(w-76,h-76)
        gap=size/max(1,m-1)
        ox=(w-size)/2; oy=(h-size)/2
        self.draw_positions={node:(ox+node[1]*gap, oy+node[0]*gap) for node in self.graph.nodes}
        if m > 22:
            c.create_text(w/2, 16, text="Для великих мереж лінії та вузли показано спрощено", fill="#64748b")
        for a,b,attrs in self.graph.edges(data=True):
            is_diag=attrs.get('kind') == 'diagonal'
            is_wrap=self.graph.graph.get('kind')=='torus' and (abs(a[0]-b[0])>1 or abs(a[1]-b[1])>1)
            color='#7c3aed' if is_wrap else '#0d9488' if is_diag else '#cbd5e1'
            self.draw_connection(a,b,color,1.8 if is_diag or is_wrap else 1.1)
        for a,b in zip(self.route,self.route[1:]):
            if a in self.draw_positions and b in self.draw_positions:
                self.draw_connection(a,b,'#16a34a',4)
        if self.broadcast:
            for node,parent in self.broadcast.parents.items():
                if parent is not None:
                    self.draw_connection(parent,node,'#16a34a',2.8)
        r = 5 if m>18 else 7 if m>10 else 11
        for node,(x,y) in self.draw_positions.items():
            color = "#dc2626" if node in self.failed_nodes else "#d97706" if node == self._selected_source else "#15803d" if (node in self.route or (self.broadcast and node in self.broadcast.reached)) else "#1d4ed8"
            c.create_oval(x-r,y-r,x+r,y+r,fill=color,outline="white",width=1.2)
            if m<=10:
                c.create_text(x,y-16,text=f"{node[0]},{node[1]}",fill="#334155",font=("Segoe UI",8))

    def do_route(self):
        try:
            self._selected_source = None
            self._set_selection_hint()
            a=self.parse_node(self.source_var.get())
            b=self.parse_node(self.target_var.get())
            path=one_to_one(self.graph,a,b,self.failed_nodes,self.failed_edges)
            self.route=path or []
            self.broadcast=None
            if path:
                self.selection_hint.set("Маршрут побудовано. Натисніть на джерело нового маршруту")
                self.status.set(f"ONE-TO-ONE: {a} → {b}; переходів: {len(path)-1}")
            self.redraw()
            if path:
                self.log(f"ONE-TO-ONE  {a} → {b}\nПереходів: {len(path)-1}\nМаршрут: {' → '.join(map(str,path))}\nАлгоритм: координатно-пріоритетні хвилі з урахуванням діагоналей; мінімальна кількість переходів серед доступних шляхів (усі канали рівновартісні).")
            else:
                if a in self.failed_nodes:
                    reason=f"відправник {a} несправний"
                elif b in self.failed_nodes:
                    reason=f"отримувач {b} несправний"
                else:
                    reason="між справними вузлами немає доступного маршруту"
                self.log(f"ONE-TO-ONE {a} → {b}: {reason}")
                self.status.set("Маршрут недоступний: " + reason)
        except Exception as exc:
            self._error(str(exc))

    def do_broadcast(self):
        self._reset_mouse_selection()
        try:
            a=self.parse_node(self.source_var.get())
            result=one_to_all(self.graph,a,self.failed_nodes,self.failed_edges)
            self.broadcast=result
            self.route=[]
            self.redraw()
            available=len(self.graph)-len(self.failed_nodes)
            if a in self.failed_nodes:
                self.log(f"ONE-TO-ALL не виконано: джерело {a} несправне. Передач: 0.")
                self.status.set("ONE-TO-ALL не виконано: несправне джерело")
                return
            self.log(f"ONE-TO-ALL з {a}\nДосягнуто: {len(result.reached)} із {available} справних вузлів\nТактів: {max(result.rounds.values(),default=0)}\nПередач: {result.transmissions}\nПринцип: поширення хвилями по суміжних зв'язках; кожен вузол отримує повідомлення один раз.")
        except Exception as exc:
            self._error(str(exc))

    def do_all(self):
        self._reset_mouse_selection()
        if len(self.graph)>256:
            self._error("Для демонстрації ALL-TO-ALL вибери не більше 256 вузлів")
            return
        data=all_to_all(self.graph,self.failed_nodes,self.failed_edges)
        self.route=[]; self.broadcast=None; self.redraw()
        self.log("ALL-TO-ALL (послідовна модель)\n"+"\n".join(f"{k}: {v}" for k,v in data.items())+
                 "\nПринцип: окремий ONE-TO-ALL від кожного справного вузла; одночасне навантаження не моделюється.")

    def do_mapping(self):
        self._reset_mouse_selection()
        try:
            if self.graph.graph.get('kind') != 'modified':
                raise ValueError("Спочатку обери модифіковану решітку")
            data=map_to_mesh(self.graph)
            a=self.parse_node(self.source_var.get())
            b=self.parse_node(self.target_var.get())
            note = ""
            if not self.graph.has_edge(a,b):
                a,b = next((u,v) for u,v,attrs in self.graph.edges(data=True)
                           if attrs.get("kind") == "diagonal")
                note = "Приклад відображення діагонального зв’язку:\n"
            route=data['routes'][frozenset((a,b))]
            if route[0]!=a:
                route=list(reversed(route))
            self.log(f"ВІДОБРАЖЕННЯ НА ЗВИЧАЙНУ РЕШІТКУ\n"
                     f"Вузли: відображення (i,j) → (i,j)\n"
                     f"Фізичних ребер решітки: {data['base_edges']}\n"
                     f"Максимальна довжина відображення ребра: {data['max_dilation']}\n"
                     f"Середня довжина: {data['mean_dilation']:.4f}\n"
                     f"Максимум накладених віртуальних ребер на канал: {data['max_load']}\n"
                     f"{note}Обране ребро: {a} — {b}; відображення: {route}\n"
                     "Важливо: діагональне ребро емулюється ДВОМА переходами, а не фізичною діагоналлю.")
        except Exception as exc:
            self._error(str(exc))

    def _drain_queue(self):
        """Вся взаємодія з Tk виконується тільки в головному потоці."""
        try:
            while True:
                callback, args = self._results.get_nowait()
                callback(*args)
        except queue.Empty:
            pass
        self.after(40, self._drain_queue)

    def _background_job(self, label, work, show):
        generation=self._generation
        token=self._task_ids.get(label,0)+1
        self._task_ids[label]=token
        self.status.set(f"Виконується {label}...")
        def runner():
            try:
                result=work()
                self._results.put((self._job_finished,(label,result,show,generation,token)))
            except Exception as exc:
                error=str(exc)
                self._results.put((self._job_error,(label,error,generation,token)))
        threading.Thread(target=runner, daemon=True).start()

    def _job_finished(self,label,result,show,generation,token):
        if generation!=self._generation or token!=self._task_ids.get(label):
            return
        success=show(result)
        if success is False:
            self.status.set(f"Не завершено: {label}")
        else:
            self.status.set(f"Завершено: {label}")

    def _job_error(self,label,error,generation,token):
        if generation==self._generation and token==self._task_ids.get(label):
            self._error(f"{label}: {error}")

    def do_parallel_all(self):
        self._reset_mouse_selection()
        if len(self.graph)>64:
            self._error('Для тактової моделі вибери не більше 64 вузлів (m ≤ 8)')
            return
        graph=self.graph.copy(); bad=set(self.failed_nodes); broken=set(self.failed_edges)
        def show(result):
            self.log(f"ТАКТОВИЙ ALL-TO-ALL\nВузлів: {result['nodes']}\n"
                     f"Доставлено повідомлень: {result['delivered']}/{result['required']}\n"
                     f"Тактів: {result['rounds']}\nПередач: {result['transmissions']}\n"
                     f"Завершено: {result['complete']}\n"
                     f"Приклад перших 12 пересилань (такт, від, до, пакет):\n"
                     + '\n'.join(map(str,result['events'][:12])) +
                     "\nМодель: один вузол бере участь максимум в одній пересилці за такт; кожен пакет зберігається після отримання.")
        self._background_job('тактового ALL-TO-ALL',lambda: parallel_all_to_all(graph,bad,broken),show)

    def do_matrix(self):
        self._reset_mouse_selection()
        if len(self.graph)>64:
            self._error('Для множення вибери m ≤ 8 (N ≤ 64)')
            return
        graph=self.graph.copy();bad=set(self.failed_nodes);broken=set(self.failed_edges)
        def show(result):
            if not result['complete']:
                self.log(f"МНОЖЕННЯ МАТРИЦЬ: не завершено. {result['reason']}")
                return False
            self.log(f"РОЗПОДІЛЕНЕ МНОЖЕННЯ A×B\n"
                     f"Розмір матриць: {result['n']}×{result['n']}; вузлів: {result['n']}\n"
                     f"Схема: вузол r зберігає рядок A[r] та B[r]; рядки B поширюються між усіма вузлами.\n"
                     f"Тактів комунікації: {result['communication_rounds']}\n"
                     f"Передач рядків B: {result['transmissions']}\n"
                     f"Арифметичних множень: {result['multiplications']}\n"
                     f"Перевірка проти централізованого обчислення: {result['verified']}\n"
                     f"Контрольна сума C: {result['matrix_checksum']}\n"
                     f"Перші значення першого рядка C: {result['sample']}\n"
                     "Модельна одиниця часу — 1 передача рядка, не секунди реального обладнання.")
        self._background_job('множення матриць',lambda: matrix_multiplication_experiment(graph,failed_nodes=bad,failed_edges=broken),show)

    def do_experiments(self):
        self._reset_mouse_selection()
        if len(self.graph)>64:
            self._error('Для порівняння симуляцій вибери m ≤ 8')
            return
        m=self.graph.graph['m']
        def work():
            rows=[]
            for kind,label in [('mesh','Решітка'),('modified','Наша топологія'),('torus','Тор')]:
                graph=make_graph(m,kind)
                data=matrix_multiplication_experiment(graph)
                rows.append(dict(Топологія=label, N=len(graph), E=graph.number_of_edges(),
                                 Тактів=data['communication_rounds'],
                                 Передач=data['transmissions'],
                                 Правильний_результат=data['verified'],
                                 Контрольна_сума=data['matrix_checksum']))
            return rows
        def show(rows):
            self.experiment_rows=rows
            self._experiment_generation=self._generation
            self.log(format_experiment_table(rows))
            if self.failed_nodes or self.failed_edges:
                self.log("Примітка: порівняння проводиться для НЕУШКОДЖЕНИХ топологій; поточні відмови не враховано.")
        self._background_job('порівняння симуляцій',work,show)

    def export_experiments(self):
        if not self.experiment_rows or self._experiment_generation != self._generation:
            self._error("Немає актуальних симуляцій для цієї конфігурації. Спочатку натисни 'Порівняти симуляції'.")
            return
        path=filedialog.asksaveasfilename(defaultextension='.csv',
                 filetypes=[('CSV','*.csv')],initialfile='simulation_results.csv')
        if not path:
            return
        with open(path,'w',encoding='utf-8-sig',newline='') as f:
            w=csv.DictWriter(f,fieldnames=self.experiment_rows[0].keys(),delimiter=';')
            w.writeheader()
            for row in self.experiment_rows:
                w.writerow({**row, "Правильний_результат": "Так" if row["Правильний_результат"] else "Ні"})
        self.log(f'Збережено порівняння симуляцій: {path}')

    def do_metrics(self):
        self._reset_mouse_selection()
        if self.metrics_rows and self._metrics_generation == self._generation:
            if self._metrics_logged_generation == self._generation:
                self.status.set("Характеристики вже розраховано для поточної конфігурації")
                return
            self._show_metrics(self.metrics_rows)
            self.status.set("Характеристики виведено повторно після очищення журналу")
            return
        if self.failed_nodes:
            self.log("Характеристики рахуються для неушкоджених базових топологій, незалежно від поточних відмов.")
        m=self.graph.graph["m"]
        generation=self._generation
        token=self._task_ids.get('metrics',0)+1
        self._task_ids['metrics']=token
        self.status.set("Розрахунок характеристик...")
        threading.Thread(target=self._metrics_worker,args=(m,generation,token),daemon=True).start()

    def _metrics_worker(self,m,generation,token):
        try:
            cases=[("Решітка",make_graph(m,"mesh")),("Наша топологія",make_graph(m,"modified"))]
            if m>=3:
                cases.append(("Тор",make_graph(m,"torus")))
            if not ((m*m)&(m*m-1)):
                cases.append(("Гіперкуб",make_graph(m,"hypercube")))
            rows=[(name,cost_metrics(g)) for name,g in cases]
            self._results.put((self._metrics_finished,(rows,None,generation,token)))
        except Exception as exc:
            self._results.put((self._metrics_finished,([],str(exc),generation,token)))

    def _metrics_finished(self,rows,error,generation,token):
        if generation != self._generation or token != self._task_ids.get('metrics'):
            return
        if error:
            self.status.set("Помилка розрахунку")
            self.log(error)
            return
        self.metrics_rows=rows
        self._metrics_generation=self._generation
        self._show_metrics(rows)
        self.status.set("Розрахунок завершено")

    def _show_metrics(self, rows):
        lines=["Характеристики (повний зв'язний граф):", "C=N×S; T=N×Dсер/E", ""]
        for name,d in rows:
            lines.append(f"{name}: N={d['N']}, E={d['E']}, S={d['S']}, D={d['D']}, Dсер={d['D_avg']:.4f}, C={d['C']}, T={d['T']:.4f}")
        self.log("\n".join(lines))
        self._metrics_logged_generation=self._generation

    def export_csv(self):
        if not self.metrics_rows or self._metrics_generation != self._generation:
            self._error("Немає актуальних характеристик. Спочатку натисни 'Характеристики' і дочекайся результатів")
            return
        path=filedialog.asksaveasfilename(defaultextension=".csv",filetypes=[("CSV", "*.csv")],initialfile="topology_metrics.csv")
        if not path:
            return
        with open(path,"w",newline="",encoding="utf-8-sig") as f:
            writer=csv.writer(f,delimiter=";")
            writer.writerow(["Топологія","N","E","S","D","D_avg","C","T"])
            for name,data in self.metrics_rows:
                writer.writerow([name]+[round(data[key],4) if key in ("D_avg","T") else data[key]
                                       for key in ("N","E","S","D","D_avg","C","T")])
        self.log(f"Експортовано CSV: {path}")
