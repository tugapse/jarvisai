from ai.services import progress_eta as pe


def test_left_is_elapsed_per_file_times_files_left():
    now = [0.0]
    run = pe.Progress(4, clock=lambda: now[0])
    now[0] = 60
    first = run.finish(60)
    assert (first.seconds, first.waited, first.elapsed, first.left) == (60, 0, 60, 180)
    now[0] = 360                           # the model took 60 s but the file waited 4 minutes first
    second = run.finish(60)
    assert second.waited == 240 and second.elapsed == 360 and second.left == 360
    now[0] = 400
    run.finish(40)
    now[0] = 410
    assert run.finish(10).left == 0


def test_render():
    step = pe.Step(seconds=12.34, waited=30, elapsed=245, done=1, total=3, left=490)
    assert pe.render(step) == "12.3s (+30s waiting) · elapsed 4m05s · ~8m10s left"
    quick = pe.Step(seconds=2, waited=1, elapsed=2, done=3, total=3, left=0)
    assert pe.render(quick) == "2.0s · elapsed 2s"
    assert pe.render_left(step) == "~8m10s left" and pe.render_left(None) == ""
    assert pe.duration(4000) == "1h06m"
