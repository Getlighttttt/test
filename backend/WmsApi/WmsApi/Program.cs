using Microsoft.AspNetCore.Authentication.Cookies;
using Microsoft.EntityFrameworkCore;
using Microsoft.EntityFrameworkCore.Infrastructure;
using Microsoft.EntityFrameworkCore.Storage;
using WmsApi.Data;
using WmsApi.Services;

var builder = WebApplication.CreateBuilder(args);

builder.Services.AddDbContext<Db1Context>(o =>
    o.UseNpgsql(builder.Configuration.GetConnectionString("Db1")));
builder.Services.AddDbContext<Db2Context>(o =>
    o.UseNpgsql(builder.Configuration.GetConnectionString("Db2")));
builder.Services.AddScoped<MovementLogger>();

builder.Services.AddDbContext<AiDbContext>(o =>
    o.UseNpgsql(builder.Configuration.GetConnectionString("Db1")));
builder.Services.AddScoped<AiMaintenanceService>();
builder.Services.AddHostedService<AiRetentionService>();

builder.Services.AddHttpClient("ai", client =>
{
    client.BaseAddress = new Uri(
        builder.Configuration["AI_SERVICE_URL"]
        ?? builder.Configuration["Ai:BaseUrl"]
        ?? "http://localhost:8002");
    client.DefaultRequestHeaders.Add("X-API-Key", builder.Configuration["Ai:ApiKey"] ?? "dev-ml-key");
    client.Timeout = TimeSpan.FromSeconds(20);
});

builder.Services.AddHttpClient("ml", c =>
{
    c.BaseAddress = new Uri(builder.Configuration["ML_SERVICE_URL"]
                            ?? builder.Configuration["Ml:BaseUrl"]
                            ?? "http://localhost:8000");
    c.DefaultRequestHeaders.Add("X-API-Key", builder.Configuration["Ml:ApiKey"] ?? "dev-ml-key");
    c.Timeout = TimeSpan.FromSeconds(10);
});

builder.Services.AddControllers();
builder.Services.AddEndpointsApiExplorer();
builder.Services.AddSwaggerGen();

builder.Services.AddAuthentication(CookieAuthenticationDefaults.AuthenticationScheme)
    .AddCookie(o =>
    {
        o.Cookie.Name = "wms_session";
        o.Cookie.HttpOnly = true;
        o.Cookie.SameSite = SameSiteMode.Lax;
        o.ExpireTimeSpan = TimeSpan.FromHours(8);
        o.SlidingExpiration = true;
        o.Events.OnRedirectToLogin = ctx => { ctx.Response.StatusCode = 401; return Task.CompletedTask; };
        o.Events.OnRedirectToAccessDenied = ctx => { ctx.Response.StatusCode = 403; return Task.CompletedTask; };
    });
builder.Services.AddAuthorization();

var app = builder.Build();

using (var scope = app.Services.CreateScope())
{
    var db1 = scope.ServiceProvider.GetRequiredService<Db1Context>();
    db1.Database.EnsureCreated();
    await MasterDataBootstrapper.EnsureAsync(db1);
    
    try
    {
        var ai = scope.ServiceProvider.GetRequiredService<AiDbContext>();
        await AiBootstrapper.EnsureAsync(ai, app.Logger);
    }
    catch (Exception ex)
    {
        app.Logger.LogError(ex, "AI module tables could not be prepared.");
    }

    var db2 = scope.ServiceProvider.GetRequiredService<Db2Context>();

    var db2Creator = db2.Database.GetService<IRelationalDatabaseCreator>();
    if (!db2Creator.Exists())
        db2Creator.Create();
    var hasMovementLogs = db2.Database.SqlQueryRaw<int>(
            "SELECT COUNT(*)::int AS \"Value\" FROM information_schema.tables WHERE table_name = 'MovementLogs'")
        .AsEnumerable().First() > 0;
    if (!hasMovementLogs)
        db2Creator.CreateTables();

    DbSeeder.Seed(db1);
    LocationBootstrapper.EnsureLocations(db1);
    OrderBootstrapper.Seed(db1);

    var syntheticRecords = ConsumptionBootstrapper.Seed(db2);
    if (syntheticRecords > 0)
        app.Logger.LogInformation("Seeded {Count} synthetic consumption records in DB2.", syntheticRecords);
}

app.UseSwagger();
app.UseSwaggerUI();

// Serve React frontend
app.UseDefaultFiles();
app.UseStaticFiles();

// Authentication
app.UseAuthentication();
app.UseAuthorization();

// Backend API
app.MapControllers();

// React Router support
app.MapFallbackToFile("index.html");

app.Run();