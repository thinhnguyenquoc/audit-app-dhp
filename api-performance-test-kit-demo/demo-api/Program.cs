var builder = WebApplication.CreateBuilder(args);

// Configure Kestrel to listen on port 5000
builder.WebHost.ConfigureKestrel(options =>
{
    options.ListenAnyIP(5000);
});

var app = builder.Build();

app.MapGet("/api/health", () => Results.Ok(new { status = "ok" }));

app.MapGet("/api/fast", async () =>
{
    await Task.Delay(20);
    return Results.Ok(new { message = "fast response", delay_ms = 20 });
});

app.MapGet("/api/medium", async () =>
{
    await Task.Delay(200);
    return Results.Ok(new { message = "medium response", delay_ms = 200 });
});

app.MapGet("/api/slow", async () =>
{
    await Task.Delay(1000);
    return Results.Ok(new { message = "slow response", delay_ms = 1000 });
});

app.MapGet("/api/random", async () =>
{
    var delay = Random.Shared.Next(50, 1501);
    await Task.Delay(delay);
    return Results.Ok(new { message = "random response", delay_ms = delay });
});

app.Run();
