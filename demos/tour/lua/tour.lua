-- A tour of Solstia, from Lua: `sol`, a small command about time.
--
-- Given an instant or a zoned date-time and some tz ids, `sol at` prints
-- the instant in each zone. `sol transitions` prints a zone's changes of
-- offset in a year, `sol month` a month's calendar there, with the days
-- that aren't 24 hours long, `sol read` what some text is, and `sol
-- between` the exact duration between two times.
--
-- The same program exists for each language Solstia supports, and they
-- all print the same text for the same arguments. See demos/README.md for
-- how to run them.

local solstia = require("solstia")
local temper = require("temper-core")
local Duration, Instant, PlainDate, PlainDateTime, TimeZone =
  solstia.Duration, solstia.Instant, solstia.PlainDate, solstia.PlainDateTime, solstia.TimeZone

local usage = "usage: sol at TIME ZONE... | sol transitions ZONE YEAR | sol month ZONE YEAR MONTH | sol read TEXT | sol between TIME TIME\n"
local months = { "January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December" }
local weekdays = { "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday" }
-- Int64s are numbers on Lua 5.3 and later, and tables on 5.1 and LuaJIT,
-- where temper-core's functions work on them.
local int64, toNumber, int64Mod = temper.int32_toint64, temper.int64_tofloat64, temper.int64_mod
local oneNanosecond = Duration.ofNanoseconds(int64(1))

-- Temper's errors are thrown as values, which pcall gives back. A
-- mistake is a Solstia error and the text it was reading, if any.
local function isSolstiaError(value)
  return temper.instance_of(value, solstia.SolstiaError)
end

local function mistake(error, text)
  return { mistake = error, text = text }
end

-- Calls `f`, rethrowing a Solstia error as a mistake in `text`.
local function reading(text, f, ...)
  local ok, result = pcall(f, ...)
  if ok then return result end
  if isSolstiaError(result) then error(mistake(result, text), 0) end
  error(result, 0)
end

-- 1 for Monday to 7 for Sunday: 1970-01-01, epoch day 0, was a Thursday.
local function weekdayNumber(date)
  local seven = int64(7)
  return toNumber(int64Mod(int64Mod(solstia.epochDay(date) + int64(3), seven) + seven, seven)) + 1
end

-- snippet: at
-- An instant, from RFC 3339 text, or RFC 9557's with a zone in brackets.
local function readTime(text)
  return reading(text, function()
    if text:find("[", 1, true) then return solstia.parseZonedDateTime(text).instant end
    return solstia.parseInstant(text)
  end)
end

local function at(time, ids)
  local instant = readTime(time)
  local zones = {}
  for i, id in ipairs(ids) do zones[i] = TimeZone.fromId(id) end
  print(instant:toString())
  for _, zone in ipairs(zones) do
    local zoned = instant:toZonedDateTime(zone)
    print(zoned:toString() .. " " .. zoned.abbreviation)
  end
end
-- end snippet

-- snippet: transitions
-- Each change of offset from `start` up to `finish`, as the wall clock
-- sees it: a gap when it jumps ahead, an overlap when it goes back.
local function transitions(zone, start, finish)
  local lines = {}
  -- Temper's null is temper.null, not nil.
  local t = temper.null_to_nil(zone:nextTransition(start:minus(oneNanosecond)))
  while t ~= nil and Instant.compare(t, finish) < 0 do
    local justBefore = t:minus(oneNanosecond)
    local before, after = zone:offsetAt(justBefore), zone:offsetAt(t)
    local change = after.seconds - before.seconds
    local kind = change > 0 and "gap" or "overlap"
    lines[#lines + 1] = ("%s: %s %s becomes %s %s, a %s %s"):format(
      t:toString(), t:toOffsetDateTime(before):toString(), zone:abbreviationAt(justBefore),
      t:toOffsetDateTime(after):toString(), zone:abbreviationAt(t), Duration(int64(math.abs(change))):toString(), kind)
    t = temper.null_to_nil(zone:nextTransition(t))
  end
  return lines
end
-- end snippet

local function startOfYear(zone, year)
  return PlainDateTime.ymdHms(year, 1, 1, 0, 0):atZone(zone).instant
end

local function yearTransitions(id, year)
  local zone = TimeZone.fromId(id)
  local start = startOfYear(zone, year)
  print(("%s in %s, from %s %s"):format(id, year, zone:offsetAt(start):toString(), zone:abbreviationAt(start)))
  local lines = transitions(zone, start, startOfYear(zone, year + 1))
  print(#lines > 0 and table.concat(lines, "\n") or "no transitions")
end

-- snippet: month
local function month(id, year, month)
  local zone = TimeZone.fromId(id)
  local first = PlainDate.ymd(year, month, 1)
  local days = solstia.daysInMonth(year, month)
  -- Each day starts at its first instant there, midnight, or when a gap
  -- at midnight ends; a skipped day starts when the next one does.
  local starts, lengths = {}, {}
  for k = 0, days do starts[k + 1] = PlainDateTime(first:plusDays(k)):atZone(zone).instant end
  for k = 1, days do lengths[k] = starts[k]:until_(starts[k + 1]) end
  print(("%s %s in %s"):format(months[month], year, id))
  print(" Mo  Tu  We  Th  Fr  Sa  Su")
  local cells = {}
  for _ = 2, weekdayNumber(first) do cells[#cells + 1] = "    " end
  for k, length in ipairs(lengths) do
    if toNumber(length.seconds) == 0 then
      cells[#cells + 1] = " -- "
    else
      cells[#cells + 1] = (" %2d%s"):format(k, toNumber(length.seconds) == 86400 and " " or "*")
    end
  end
  for row = 1, #cells, 7 do
    print((table.concat(cells, "", row, math.min(row + 6, #cells)):gsub("%s+$", "")))
  end
  for k, length in ipairs(lengths) do
    local seconds = toNumber(length.seconds)
    if seconds ~= 86400 then
      local date = first:plusDays(k - 1):toString()
      print(seconds == 0 and date .. " is skipped" or date .. " lasts " .. length:toString())
    end
  end
  for _, line in ipairs(transitions(zone, starts[1], starts[days + 1])) do print(line) end
end
-- end snippet

-- snippet: read
-- What the text is, tried as each kind it could be.
local function readDateTime(text)
  local ok, seen = pcall(solstia.parseOffsetDateTime, text)
  if ok then
    local instant = seen:toInstant()
    print(("offset date-time: %s\ninstant: %s\nepoch seconds: %s"):format(seen:toString(), instant:toString(), tostring(instant.seconds)))
    return
  end
  if not isSolstiaError(seen) then error(seen, 0) end
  local firstError = seen
  local plainOk, plain = pcall(solstia.parsePlainDateTime, text)
  if plainOk then
    print(("plain date-time: %s\nweekday: %s"):format(plain:toString(), weekdays[weekdayNumber(plain.date)]))
    return
  end
  local dateOk, date = pcall(solstia.parsePlainDate, text)
  -- The mistake as a date-time with its offset, the fullest form.
  if not dateOk then error(isSolstiaError(date) and firstError or date, 0) end
  print(("plain date: %s\nweekday: %s\nepoch day: %s"):format(date:toString(), weekdays[weekdayNumber(date)], tostring(solstia.epochDay(date))))
  print("leap year: " .. (solstia.isLeapYear(date.year) and "yes" or "no"))
end

local function read(text)
  reading(text, function()
    if text:find("[", 1, true) then
      local zoned = solstia.parseZonedDateTime(text)
      print(("zoned date-time: %s\ninstant: %s\nabbreviation: %s"):format(zoned:toString(), zoned.instant:toString(), zoned.abbreviation))
    elseif text:match("^[+-]?[Pp]") then
      local duration = solstia.parseDuration(text)
      print(("duration: %s\nseconds: %s, nanoseconds: %d"):format(duration:toString(), tostring(duration.seconds), duration.nanos))
    else
      readDateTime(text)
    end
  end)
end
-- end snippet

-- snippet: between
local function between(a, b)
  local duration = readTime(a):until_(readTime(b))
  print(("duration: %s\nseconds: %s"):format(duration:toString(), tostring(duration.seconds)))
end
-- end snippet

local args = { ... }
local command = args[1] or ""
local ok, found = pcall(function()
  if command == "at" and #args >= 3 then
    at(args[2], { (table.unpack or unpack)(args, 3) })
  elseif command == "transitions" and #args == 3 then
    yearTransitions(args[2], temper.string_toint32(args[3]))
  elseif command == "month" and #args == 4 then
    month(args[2], temper.string_toint32(args[3]), temper.string_toint32(args[4]))
  elseif command == "read" and #args == 2 then
    read(args[2])
  elseif command == "between" and #args == 3 then
    between(args[2], args[3])
  else
    return "usage"
  end
end)
if ok and found == "usage" then
  io.stderr:write(usage)
  os.exit(2)
elseif not ok then
  local m = isSolstiaError(found) and mistake(found) or type(found) == "table" and rawget(found, "mistake") and found or nil
  if not m then error(found, 0) end
  io.stderr:write("sol: ", m.mistake.message, "\n")
  -- Where in the text, in code points.
  if temper.instance_of(m.mistake, solstia.InvalidTimeText) and m.text then
    io.stderr:write("  ", m.text, "\n  ", (" "):rep(m.mistake.position), "^\n")
  end
  os.exit(2)
end
