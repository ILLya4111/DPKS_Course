"""Додаткові інтеграційні тести інтерфейсу; потрібний графічний дисплей."""
from __future__ import annotations
import csv
import tempfile
import time
from pathlib import Path
from unittest.mock import patch
from gui import App


def until(app, predicate, timeout=15):
    start=time.monotonic()
    while time.monotonic()-start<timeout:
        app.update()
        if predicate(): return
        time.sleep(0.05)
    raise AssertionError('Перевищено час очікування результату')


def run_gui_tests():
    app=App()
    try:
        app.update()
        assert len(app.graph)==16
        assert not any(w.cget('text') == 'Побудувати' for w in app.winfo_children() if 'text' in w.keys()), 'Зайвої кнопки побудови бути не повинно'
        app.m_var.set('8'); app.size_combo.event_generate('<<ComboboxSelected>>'); app.update()
        assert len(app.graph)==64 and not app.metrics_rows
        app.m_var.set('4');app.size_combo.event_generate('<<ComboboxSelected>>');app.update()
        app.do_metrics()
        until(app,lambda:bool(app.metrics_rows))
        assert app.metrics_rows[1][1]['E']==32
        before=app.output.get('1.0','end').count('Характеристики (повний зв\'язний граф)')
        app.do_metrics();app.update()
        assert app.output.get('1.0','end').count('Характеристики (повний зв\'язний граф)') == before, 'Повторна кнопка не має дублювати ту саму таблицю'
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp)/'metrics.csv'
            with patch('gui.filedialog.asksaveasfilename',return_value=str(out)):
                app.export_csv()
            with out.open(encoding='utf-8-sig',newline='') as f:
                rows=list(csv.DictReader(f,delimiter=';'))
            assert rows[1]['N']=='16' and rows[1]['D_avg']=='2.2333'
            app.m_var.set('8');app.size_combo.event_generate('<<ComboboxSelected>>');app.update()
            assert not app.metrics_rows
            out.unlink()
            with patch('gui.filedialog.asksaveasfilename',return_value=str(out)):
                app.export_csv()
            assert not out.exists(), 'Не можна експортувати неактуальні характеристики'
        app.mode_var.set('Тор');app.mode_combo.event_generate('<<ComboboxSelected>>');app.update()
        assert app.graph.graph['kind']=='torus' and len(app.graph)==64
        app.mode_var.set('Модифікована решітка');app.mode_combo.event_generate('<<ComboboxSelected>>');app.update()
        app.m_var.set('7');app.build_graph();app.update()
        assert app.m_var.get()=='8'
        app.m_var.set('4');app.size_combo.event_generate('<<ComboboxSelected>>');app.update()
        app.source_var.set('abc');app.do_route();app.update()
        assert 'ПОМИЛКА:' in app.output.get('1.0','end') and not app.route
        app.source_var.set('1;2');app.target_var.set('3,3');app.do_route();app.update()
        assert len(app.route)==3
        class Click:
            def __init__(self, x, y): self.x, self.y = x, y
        def click(node):
            x, y = app.draw_positions[node]
            app.canvas_click(Click(x, y))
            app.update()
        click((0,0))
        assert app._selected_source == (0,0) and app.source_var.get() == '0,0'
        click((3,3))
        assert app._selected_source is None and app.target_var.get() == '3,3'
        assert app.route[0] == (0,0) and app.route[-1] == (3,3)
        assert 'Маршрут побудовано' in app.selection_hint.get()
        click((1,2))
        assert app._selected_source == (1,2) and not app.route
        click((1,2))
        assert app.route == [(1,2)]
        click((0,0))
        assert app._selected_source==(0,0) and not app.route
        app.do_broadcast();app.update()
        assert app._selected_source is None and '1-й клік' in app.selection_hint.get()
        click((0,0))
        app.do_all();app.update()
        assert app._selected_source is None and '1-й клік' in app.selection_hint.get()
        app.click_mode.set(True); app.on_click_mode_changed()
        click((1,2))
        assert (1,2) in app.failed_nodes and not app.route
        click((1,2))
        assert (1,2) not in app.failed_nodes
        click((0,0)); app.source_var.set("0,0"); app.do_broadcast(); app.update()
        assert 'не виконано: джерело' in app.output.get('1.0','end')
        app.clear_failures()
        app.click_mode.set(False); app.on_click_mode_changed()
        app.clear_output()
        assert app.output.get('1.0','end').strip() == ''
        app.do_experiments()
        until(app,lambda:bool(app.experiment_rows))
        assert app.experiment_rows[1]['Тактів']==39
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp)/'simulation.csv'
            with patch('gui.filedialog.asksaveasfilename',return_value=str(out)):
                app.export_experiments()
            with out.open(encoding='utf-8-sig',newline='') as f:
                rows=list(csv.DictReader(f,delimiter=';'))
            assert rows[1]['Правильний_результат']=='Так'
        print('GUI інтеграційні тести пройдено: перебудова, стан, помилки, CSV, симуляції.')
    finally:
        app.destroy()


if __name__=='__main__':
    run_gui_tests()
