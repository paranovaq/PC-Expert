"""Desktop interface; Python standard library only."""
import json
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from engine import infer, load_knowledge, save_knowledge


class Application:
    def __init__(self, root):
        self.root = root
        self.data = load_knowledge()
        self.result = None
        self.variables = {}
        self.row_ids = {}
        root.title("PC Expert — диагностика неисправностей ПК")
        root.geometry("1180x800")
        root.minsize(940, 650)
        style = ttk.Style(root)
        style.theme_use("clam")
        style.configure("TLabel", font=("Segoe UI", 10))
        style.configure("TButton", font=("Segoe UI", 10), padding=6)
        style.configure("Title.TLabel", font=("Segoe UI", 21, "bold"))
        style.configure("Treeview", rowheight=30, font=("Segoe UI", 10))
        style.configure("Treeview.Heading", font=("Segoe UI", 10, "bold"))
        head = ttk.Frame(root, padding=16)
        head.pack(fill="x")
        ttk.Label(head, text="PC Expert", style="Title.TLabel").pack(anchor="w")
        ttk.Label(head, text="Экспертная система диагностики неисправностей ПК • прямой вывод и модель Байеса").pack(anchor="w")
        ttk.Label(head, text="Учебная модель: проценты отражают оценки внутри базы, а не измеренную точность диагностики.", foreground="#925400").pack(anchor="w", pady=(6, 0))
        self.tabs = ttk.Notebook(root)
        self.tabs.pack(fill="both", expand=True, padx=16)
        self.survey = ttk.Frame(self.tabs, padding=10)
        self.results = ttk.Frame(self.tabs, padding=10)
        self.graph = ttk.Frame(self.tabs, padding=10)
        self.editor = ttk.Frame(self.tabs, padding=10)
        for frame, title in ((self.survey,"1. Симптомы"),(self.results,"2. Диагноз и объяснение"),(self.graph,"3. Цепочка вывода"),(self.editor,"4. База знаний")):
            self.tabs.add(frame, text=title)
        self.status = tk.StringVar(value=f"База: {len(self.data['rules'])} правил, {len(self.data['diagnoses'])} гипотеза. Выберите известные симптомы.")
        ttk.Label(root, textvariable=self.status, padding=10).pack(fill="x")
        self.build_survey()
        self.build_results()
        self.build_graph()
        self.build_editor()

    def build_survey(self):
        for child in self.survey.winfo_children():
            child.destroy()
        self.variables = {}
        actions = ttk.Frame(self.survey)
        actions.pack(fill="x", pady=(0,8))
        ttk.Button(actions,text="Провести диагностику",command=self.diagnose).pack(side="left")
        ttk.Button(actions,text="Сбросить ответы",command=self.reset).pack(side="left",padx=8)
        ttk.Button(actions,text="Пример: перегрев CPU",command=self.example).pack(side="left")
        ttk.Label(self.survey,text="Отмечайте только проверенные признаки. «Нет» — признак проверен и отсутствует; «Не знаю» — данных нет.",wraplength=1050).pack(anchor="w",pady=(0,8))
        container = ttk.Frame(self.survey)
        container.pack(fill="both",expand=True)
        canvas = tk.Canvas(container,highlightthickness=0,background="#f3f5f8")
        bar = ttk.Scrollbar(container,orient="vertical",command=canvas.yview)
        canvas.configure(yscrollcommand=bar.set)
        bar.pack(side="right",fill="y")
        canvas.pack(side="left",fill="both",expand=True)
        body = ttk.Frame(canvas,padding=10)
        window = canvas.create_window((0,0),window=body,anchor="nw")
        body.bind("<Configure>",lambda event: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.bind("<Configure>",lambda event: canvas.itemconfigure(window,width=event.width))
        def wheel(event):
            canvas.yview_scroll(int(-event.delta / 120), "units")
        canvas.bind("<MouseWheel>", wheel)
        current = None
        for s in self.data["symptoms"]:
            if s["group"] != current:
                current = s["group"]
                ttk.Label(body,text=current,font=("Segoe UI",12,"bold")).pack(anchor="w",pady=(12,5))
            row = ttk.Frame(body)
            row.pack(fill="x",pady=3)
            ttk.Label(row,text=s["label"],wraplength=620).pack(side="left",fill="x",expand=True)
            var = tk.StringVar(value="Не знаю")
            var.trace_add("write", self.answer_changed)
            self.variables[s["id"]] = var
            for value in ("Да","Нет","Не знаю"):
                ttk.Radiobutton(row,text=value,variable=var,value=value,width=9).pack(side="left")
            row.bind("<MouseWheel>",wheel)
            for child in row.winfo_children():
                child.bind("<MouseWheel>",wheel)

    def build_results(self):
        ttk.Button(self.results,text="Экспортировать результат в JSON",command=self.export).pack(anchor="w",pady=(0,8))
        table_frame = ttk.Frame(self.results)
        table_frame.pack(fill="x")
        self.table = ttk.Treeview(table_frame,columns=("name","score","rule"),show="headings",height=8,selectmode="browse")
        for key, text, width in (("name","Возможная причина",620),("score","Оценка Байеса",140),("rule","Правило сработало",160)):
            self.table.heading(key,text=text)
            self.table.column(key,width=width,anchor="w")
        table_scroll = ttk.Scrollbar(table_frame,orient="vertical",command=self.table.yview)
        self.table.configure(yscrollcommand=table_scroll.set)
        self.table.pack(side="left",fill="x",expand=True)
        table_scroll.pack(side="right",fill="y")
        self.table.bind("<<TreeviewSelect>>",self.explain)
        self.details = self.text_area(self.results)
        self.set_text(self.details,"Здесь появятся вероятные причины, рекомендации и объяснение после диагностики.")

    @staticmethod
    def text_area(parent):
        frame = ttk.Frame(parent)
        frame.pack(fill="both",expand=True,pady=(8,0))
        text = tk.Text(frame,wrap="word",font=("Consolas",11),padx=12,pady=12,undo=True)
        scroll = ttk.Scrollbar(frame,orient="vertical",command=text.yview)
        text.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right",fill="y")
        text.pack(fill="both",expand=True)
        return text

    @staticmethod
    def set_text(widget, value, editable=False):
        widget.configure(state="normal")
        widget.delete("1.0","end")
        widget.insert("1.0",value)
        widget.configure(state="normal" if editable else "disabled")

    def build_graph(self):
        ttk.Label(self.graph,text="Каждая строка — сработавшее правило. Производные факты могут стать условиями следующих правил.").pack(anchor="w")
        frame = ttk.Frame(self.graph)
        frame.pack(fill="both",expand=True,pady=10)
        self.canvas = tk.Canvas(frame,background="#edf2f7",highlightthickness=0)
        vertical = ttk.Scrollbar(frame,orient="vertical",command=self.canvas.yview)
        horizontal = ttk.Scrollbar(frame,orient="horizontal",command=self.canvas.xview)
        self.canvas.configure(yscrollcommand=vertical.set,xscrollcommand=horizontal.set)
        vertical.pack(side="right",fill="y")
        horizontal.pack(side="bottom",fill="x")
        self.canvas.pack(fill="both",expand=True)

    def build_editor(self):
        actions = ttk.Frame(self.editor)
        actions.pack(fill="x")
        ttk.Button(actions,text="Проверить JSON",command=self.check_editor).pack(side="left")
        ttk.Button(actions,text="Сохранить и применить",command=self.save_editor).pack(side="left",padx=8)
        ttk.Button(actions,text="Импорт JSON…",command=self.import_editor).pack(side="left")
        ttk.Label(self.editor,text="Редактор всей базы: symptoms — вопросы; diagnoses — гипотезы и вероятности; rules — условия when, заключение then и пояснение text.",wraplength=1050).pack(anchor="w",pady=8)
        self.json_editor = self.text_area(self.editor)
        self.set_text(self.json_editor,json.dumps(self.data,ensure_ascii=False,indent=2),editable=True)

    def parsed_editor(self):
        from engine import validate
        return validate(json.loads(self.json_editor.get("1.0","end")))

    def check_editor(self):
        try:
            data = self.parsed_editor()
            messagebox.showinfo("Проверка",f"База корректна. Правил: {len(data['rules'])}.")
        except (ValueError,TypeError) as error:
            messagebox.showerror("Ошибка базы",str(error))

    def save_editor(self):
        try:
            data = self.parsed_editor()
            save_knowledge(data)
            self.data = data
            self.build_survey()
            self.clear_result()
            self.status.set("База сохранена и применена. Предыдущая версия — knowledge.json.bak. Ответы сброшены.")
        except (ValueError,TypeError,OSError) as error:
            messagebox.showerror("Сохранение не выполнено",str(error))

    def import_editor(self):
        path = filedialog.askopenfilename(filetypes=[("База знаний JSON","*.json")])
        if path:
            try:
                content = load_knowledge(path)
                self.set_text(self.json_editor,json.dumps(content,ensure_ascii=False,indent=2),editable=True)
                self.status.set("База импортирована в редактор. Для применения нажмите «Сохранить и применить».")
            except (ValueError,TypeError,OSError) as error:
                messagebox.showerror("Ошибка импорта",str(error))

    def clear_result(self):
        self.result = None
        self.table.delete(*self.table.get_children())
        self.row_ids.clear()
        self.canvas.delete("all")
        self.set_text(self.details,"Проведите диагностику по текущим ответам.")

    def answer_changed(self, *_):
        if self.result is not None:
            self.clear_result()
            self.status.set("Ответы изменены. Проведите диагностику заново.")

    def reset(self):
        for var in self.variables.values():
            var.set("Не знаю")
        self.clear_result()
        self.status.set("Ответы и результаты сброшены.")

    def example(self):
        self.reset()
        values = {"cpu_hot":True,"load_crash":True,"fan_loud":True,"power_cuts":True,"gpu_hot":False,"cpu_fan_stopped":False,"dust":False}
        for key,value in values.items():
            if key in self.variables:
                self.variables[key].set("Да" if value else "Нет")
        self.diagnose()

    def diagnose(self):
        mapping = {"Да": True,"Нет":False,"Не знаю":None}
        answers = {key:mapping[var.get()] for key,var in self.variables.items()}
        if all(v is None for v in answers.values()):
            messagebox.showinfo("Недостаточно данных","Ответьте хотя бы на один вопрос. Неизвестные симптомы не участвуют в расчёте.")
            return
        self.result = infer(self.data,answers)
        self.table.delete(*self.table.get_children())
        self.row_ids.clear()
        for diagnosis in self.result["diagnoses"]:
            item = self.table.insert("","end",values=(diagnosis["label"],f"{diagnosis['probability']:.2%}","Да" if diagnosis["supported"] else "Нет"))
            self.row_ids[item] = diagnosis
        first = self.table.get_children()[0]
        self.table.selection_set(first)
        self.table.focus(first)
        self.explain()
        self.draw_graph()
        self.tabs.select(self.results)
        self.status.set(f"Учтено ответов: {len(self.result['answers'])}; сработало правил: {len(self.result['trace'])}. Проценты нормированы по всем гипотезам.")

    def labels(self):
        labels = {s["id"]:s["label"] for s in self.data["symptoms"]}
        labels.update({r["then"]:r["text"] for r in self.data["rules"]})
        return labels

    def explain(self,event=None):
        selected = self.table.selection()
        if not selected or selected[0] not in self.row_ids:
            return
        d = self.row_ids[selected[0]]
        labels = self.labels()
        lines = [d["label"],f"Оценка внутри модели: {d['probability']:.2%}; априорная вероятность: {d['prior']:.2%}.",
                 "\nРекомендации",d["advice"],"\nОбъяснение продукционного вывода"]
        needed = {"diagnosis:"+d["id"]}
        chain = []
        for rule in reversed(self.result["trace"]):
            if rule["then"] in needed:
                chain.append(rule)
                needed.update(rule["when"])
        if chain:
            for r in reversed(chain):
                cond = "; ".join(f"{labels.get(k,k)} = {'да' if v else 'нет'}" for k,v in r["when"].items())
                lines.append(f"{r['id']}: ЕСЛИ {cond}, ТО {r['text']}.")
        else:
            lines.append("Цепочка правил для этой гипотезы не сработала. Байесовская оценка рассчитывается независимо по наблюдаемым симптомам.")
        lines.extend(["\nРасчёт Байеса", "P(H|E) = P(H) × ∏ P(Eᵢ|H) / Σⱼ[P(Hⱼ) × ∏ P(Eᵢ|Hⱼ)]", "Для ответа «нет» используется 1 − P(симптом|H). «Не знаю» пропускается.","\nУчтённые наблюдения и их вероятности при выбранной гипотезе:"])
        for e in d["evidence"]:
            lines.append(f"• {labels[e['symptom']]}: {'да' if e['answer'] else 'нет'}; P(ответ|H) = {e['likelihood']:.2f}")
        lines.extend(["\nОграничения",self.data.get("model_note","Вероятности заданы экспертно."),"Несколько одновременных поломок требуют отдельной проверки. Сигналы BIOS зависят от производителя; температуру сравнивают с характеристиками оборудования."])
        self.set_text(self.details,"\n".join(lines))

    def draw_graph(self):
        self.canvas.delete("all")
        labels = self.labels()
        if not self.result["trace"]:
            self.canvas.create_text(24,30,anchor="nw",text="Правила не сработали. Добавьте проверенные симптомы; байесовские оценки доступны во вкладке результатов.",width=850,font=("Segoe UI",12))
        for index,r in enumerate(self.result["trace"]):
            y = 20 + index * 155
            left = "\n".join(f"{'ДА' if v else 'НЕТ'}: {labels.get(k,k)}" for k,v in r["when"].items())
            for x1,x2,color in ((20,475,"#ffffff"),(565,1020,"#dcecfb")):
                self.canvas.create_rectangle(x1,y,x2,y+125,fill=color,outline="#a8b8c8",width=1)
            self.canvas.create_text(34,y+15,text=left,anchor="nw",width=425,font=("Segoe UI",11))
            self.canvas.create_line(480,y+62,558,y+62,arrow="last",width=2,fill="#356a9a")
            self.canvas.create_text(520,y+38,text=r["id"],font=("Segoe UI",10,"bold"))
            self.canvas.create_text(580,y+18,text=f"{r['then']}\n\n{r['text']}",anchor="nw",width=425,font=("Segoe UI",11))
        self.canvas.configure(scrollregion=self.canvas.bbox("all"))

    def export(self):
        if not self.result:
            messagebox.showinfo("Экспорт","Сначала проведите диагностику.")
            return
        path = filedialog.asksaveasfilename(defaultextension=".json",initialfile="diagnosis.json",filetypes=[("Результат JSON","*.json")])
        if path:
            try:
                from datetime import datetime
                report = {"created_at":datetime.now().astimezone().isoformat(),"model_note":self.data.get("model_note"),"knowledge":self.data,"result":self.result}
                with open(path,"w",encoding="utf-8") as file:
                    json.dump(report,file,ensure_ascii=False,indent=2)
                self.status.set(f"Результат сохранён: {path}")
            except OSError as error:
                messagebox.showerror("Ошибка экспорта",str(error))


def main():
    root = tk.Tk()
    try:
        Application(root)
    except (ValueError,OSError) as error:
        messagebox.showerror("Не удалось загрузить базу знаний",str(error))
        root.destroy()
        return
    root.mainloop()


if __name__ == "__main__":
    main()
